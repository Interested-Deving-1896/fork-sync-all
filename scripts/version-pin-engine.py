#!/usr/bin/env python3
"""FSA version pin engines: proposal authoring (PVE) and verification (VPE).

The first adapter is deliberately narrow: GitHub Actions workflow references.
The proposal command never changes the canonical pin set. Reviewers must promote
a proposal to an approved pin through a normal reviewed repository change.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

try:
    import yaml
    from yaml.nodes import MappingNode, ScalarNode, SequenceNode
except ImportError as exc:  # pragma: no cover - exercised by the CLI in CI
    raise SystemExit("PyYAML is required for parser-backed workflow analysis; install the pinned CI dependency") from exc

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_CONFIG = ROOT / "config" / "version-pins.json"
SHA_RE = re.compile(r"^[a-fA-F0-9]{40}$")
ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]*$")
ACTION_RE = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+(?:/[^@\s]+)?$")
PIN_FIELDS = {"id", "kind", "uses", "version", "commit", "status", "reason",
              "requested_by", "approval"}
APPROVAL_FIELDS = {"approved_by", "reference"}


def nonempty_string(value: object, maximum: int) -> bool:
    return isinstance(value, str) and bool(value.strip()) and len(value) <= maximum


def load_config(path: Path) -> dict:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"cannot read valid JSON from {path}: {exc}") from exc
    if not isinstance(data, dict) or set(data) != {"schema_version", "policy", "pins"}:
        raise ValueError("pin set must contain only schema_version, policy, and pins")
    if data.get("schema_version") != "1.0":
        raise ValueError("pin set schema_version must be '1.0'")
    policy = data.get("policy")
    if (not isinstance(policy, dict) or set(policy) != {"mode"}
            or not isinstance(policy.get("mode"), str)
            or policy.get("mode") not in {"audit", "warn", "strict"}):
        raise ValueError("policy must contain only mode: audit, warn, or strict")
    pins = data.get("pins")
    if not isinstance(pins, list):
        raise ValueError("pins must be an array")
    seen_ids, seen_uses = set(), set()
    for index, pin in enumerate(pins):
        prefix = f"pins[{index}]"
        if not isinstance(pin, dict):
            raise ValueError(f"{prefix} must be an object")
        unknown = set(pin) - PIN_FIELDS
        if unknown:
            raise ValueError(f"{prefix} contains unsupported fields: {', '.join(sorted(unknown))}")
        required = ("id", "kind", "uses", "version", "commit", "status", "reason")
        missing = [key for key in required if key not in pin]
        if missing:
            raise ValueError(f"{prefix} missing required fields: {', '.join(missing)}")
        if not nonempty_string(pin["id"], 160) or not ID_RE.fullmatch(pin["id"]):
            raise ValueError(f"{prefix}.id must match the canonical pin ID format (max 160 characters)")
        if pin["kind"] != "github_action":
            raise ValueError(f"{prefix}.kind is unsupported: {pin['kind']}")
        if (not nonempty_string(pin["uses"], 300) or len(pin["uses"]) < 3
                or not ACTION_RE.fullmatch(pin["uses"])):
            raise ValueError(f"{prefix}.uses must identify an action/reusable workflow without @ref")
        if not nonempty_string(pin["version"], 128):
            raise ValueError(f"{prefix}.version must be a non-empty string (max 128 characters)")
        if not isinstance(pin["commit"], str) or not SHA_RE.fullmatch(pin["commit"]):
            raise ValueError(f"{prefix}.commit must be a full 40-character Git commit SHA")
        if not isinstance(pin["status"], str) or pin["status"] not in {"proposed", "approved"}:
            raise ValueError(f"{prefix}.status must be proposed or approved")
        if not nonempty_string(pin["reason"], 1000) or len(pin["reason"].strip()) < 8:
            raise ValueError(f"{prefix}.reason must contain 8-1000 non-whitespace characters")
        if "requested_by" in pin and not nonempty_string(pin["requested_by"], 128):
            raise ValueError(f"{prefix}.requested_by must be a non-empty string (max 128 characters)")
        if "approval" in pin:
            approval = pin["approval"]
            if (not isinstance(approval, dict) or set(approval) != APPROVAL_FIELDS
                    or not nonempty_string(approval.get("approved_by"), 128)
                    or not nonempty_string(approval.get("reference"), 300)):
                raise ValueError(f"{prefix}.approval must contain non-empty approved_by and reference strings")
        if pin["status"] == "approved" and "approval" not in pin:
            raise ValueError(f"{prefix}: approved pins require approval.approved_by and approval.reference")
        if pin["id"] in seen_ids:
            raise ValueError(f"duplicate pin id: {pin['id']}")
        if pin["uses"] in seen_uses:
            raise ValueError(f"duplicate pin target: {pin['uses']}")
        seen_ids.add(pin["id"])
        seen_uses.add(pin["uses"])
    return data


def _walk_yaml(node: object, path: Path, found: list[dict], active: set[int]) -> None:
    """Walk composed YAML nodes without constructing arbitrary Python objects."""
    identity = id(node)
    if identity in active:
        raise ValueError(f"recursive YAML alias is not supported in {path}")
    if isinstance(node, MappingNode):
        active.add(identity)
        seen_keys = set()
        try:
            for key_node, value_node in node.value:
                if not isinstance(key_node, ScalarNode):
                    raise ValueError(f"non-scalar mapping key in {path} at line {key_node.start_mark.line + 1}")
                key = key_node.value
                if key in seen_keys:
                    raise ValueError(f"duplicate YAML mapping key {key!r} in {path} at line {key_node.start_mark.line + 1}")
                seen_keys.add(key)
                if key == "uses":
                    if not isinstance(value_node, ScalarNode):
                        raise ValueError(f"non-scalar uses value in {path} at line {value_node.start_mark.line + 1}")
                    value = value_node.value.strip()
                    if not value:
                        raise ValueError(f"empty uses value in {path} at line {value_node.start_mark.line + 1}")
                    if "@" in value:
                        target, ref = value.rsplit("@", 1)
                    else:
                        target, ref = value, ""
                    found.append({
                        "file": str(path.relative_to(ROOT)) if path.is_relative_to(ROOT) else str(path),
                        "line": value_node.start_mark.line + 1,
                        "column": value_node.start_mark.column + 1,
                        "uses": value,
                        "ref": ref,
                        "target": target,
                    })
                _walk_yaml(value_node, path, found, active)
        finally:
            active.remove(identity)
    elif isinstance(node, SequenceNode):
        active.add(identity)
        try:
            for child in node.value:
                _walk_yaml(child, path, found, active)
        finally:
            active.remove(identity)


def collect_workflow_uses(workflow_dir: Path) -> list[dict]:
    """Parse workflows as YAML; comments and quoted/nested/aliased values are handled."""
    found = []
    if not workflow_dir.exists():
        raise ValueError(f"workflow directory not found: {workflow_dir}")
    for path in sorted(workflow_dir.rglob("*")):
        if not path.is_file() or path.suffix.lower() not in {".yml", ".yaml"}:
            continue
        try:
            source = path.read_text(encoding="utf-8")
            root = yaml.compose(source, Loader=yaml.SafeLoader)
        except (OSError, UnicodeDecodeError, yaml.YAMLError) as exc:
            raise ValueError(f"cannot parse workflow YAML {path}: {exc}") from exc
        if root is None:
            continue
        _walk_yaml(root, path, found, set())
    return found

def audit(config: dict, workflow_dir: Path) -> tuple[list[dict], int]:
    pins = {pin["uses"]: pin for pin in config["pins"] if pin["status"] == "approved"}
    findings = []
    for item in collect_workflow_uses(workflow_dir):
        pin = pins.get(item["target"])
        if not item["ref"] or not SHA_RE.fullmatch(item["ref"]):
            findings.append({**item, "code": "mutable_or_unpinned_reference",
                             "severity": "high", "expected": pin["commit"] if pin else None})
            continue
        if not pin:
            findings.append({**item, "code": "missing_approved_pin",
                             "severity": "medium", "expected": None})
        elif item["ref"].lower() != pin["commit"].lower():
            findings.append({**item, "code": "pin_drift", "severity": "high",
                             "expected": pin["commit"]})
    mode = config["policy"]["mode"]
    blocking = mode == "strict" and bool(findings)
    return findings, int(blocking)


def command_propose(args: argparse.Namespace) -> int:
    if not ACTION_RE.fullmatch(args.uses) or len(args.uses) > 300:
        print("ERROR: --uses must be owner/repository[/path] without an @ref (max 300 characters)", file=sys.stderr)
        return 2
    if not SHA_RE.fullmatch(args.commit):
        print("ERROR: --commit must be a full 40-character Git commit SHA", file=sys.stderr)
        return 2
    if len(args.reason.strip()) < 8 or len(args.reason) > 1000 or not args.actor.strip() or len(args.actor) > 128:
        print("ERROR: --reason must be 8-1000 characters and --actor must be 1-128 characters", file=sys.stderr)
        return 2
    pin = {
        "id": args.id or args.uses.replace("/", "."),
        "kind": "github_action",
        "uses": args.uses,
        "version": args.version,
        "commit": args.commit.lower(),
        "status": "proposed",
        "reason": args.reason.strip(),
        "requested_by": args.actor.strip()
    }
    if (not nonempty_string(pin["version"], 128) or not ID_RE.fullmatch(pin["id"])
            or len(pin["id"]) > 160):
        print("ERROR: --version must be non-empty (max 128) and --id must use the canonical pin ID format (max 160)", file=sys.stderr)
        return 2
    output = Path(args.output)
    if output.resolve() == DEFAULT_CONFIG.resolve():
        print("ERROR: proposals may not overwrite the canonical pin set", file=sys.stderr)
        return 2
    if output.exists():
        print(f"ERROR: refusing to overwrite existing proposal: {output}", file=sys.stderr)
        return 2
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(pin, indent=2) + "\n", encoding="utf-8")
    print(f"Proposal written to {output}; it is NOT an approved canonical pin.")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    validate = sub.add_parser("validate", help="validate the canonical pin set")
    validate.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    verify = sub.add_parser("verify", help="audit or enforce workflow action pins")
    verify.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    verify.add_argument("--workflow-dir", type=Path, default=ROOT / ".github" / "workflows")
    verify.add_argument("--mode", choices=("audit", "warn", "strict"))
    propose = sub.add_parser("propose", help="write a reviewable GitHub Action pin proposal")
    propose.add_argument("--uses", required=True)
    propose.add_argument("--version", required=True)
    propose.add_argument("--commit", required=True)
    propose.add_argument("--reason", required=True)
    propose.add_argument("--actor", required=True)
    propose.add_argument("--id")
    propose.add_argument("--output", required=True)
    args = parser.parse_args()

    if args.command == "propose":
        return command_propose(args)
    try:
        config = load_config(args.config)
        if args.command == "validate":
            print(f"version-pin-engine: {len(config['pins'])} pin(s) structurally valid")
            return 0
        if args.mode:
            config["policy"]["mode"] = args.mode
        findings, blocked = audit(config, args.workflow_dir)
        print(json.dumps({"engine": "version-pinned", "mode": config["policy"]["mode"],
                          "findings": findings, "finding_count": len(findings),
                          "enforced": config["policy"]["mode"] == "strict",
                          "blocked": bool(blocked)}, indent=2))
        return 1 if blocked else 0
    except ValueError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
