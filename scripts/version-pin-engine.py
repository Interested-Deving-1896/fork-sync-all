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

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_CONFIG = ROOT / "config" / "version-pins.json"
SHA_RE = re.compile(r"^[a-fA-F0-9]{40}$")
ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]*$")
USES_RE = re.compile(r"""^\s*uses:\s*["']?([^"'#\s]+)""")
ACTION_RE = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+(?:/[^@\s]+)?$")


def load_config(path: Path) -> dict:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"cannot read valid JSON from {path}: {exc}") from exc
    if not isinstance(data, dict) or data.get("schema_version") != "1.0":
        raise ValueError("pin set must be an object with schema_version '1.0'")
    policy = data.get("policy")
    if not isinstance(policy, dict) or policy.get("mode") not in {"audit", "warn", "strict"}:
        raise ValueError("policy.mode must be audit, warn, or strict")
    pins = data.get("pins")
    if not isinstance(pins, list):
        raise ValueError("pins must be an array")
    seen_ids, seen_uses = set(), set()
    for index, pin in enumerate(pins):
        prefix = f"pins[{index}]"
        if not isinstance(pin, dict):
            raise ValueError(f"{prefix} must be an object")
        required = ("id", "kind", "uses", "version", "commit", "status", "reason")
        missing = [key for key in required if not pin.get(key)]
        if missing:
            raise ValueError(f"{prefix} missing required fields: {', '.join(missing)}")
        if pin["kind"] != "github_action":
            raise ValueError(f"{prefix}.kind is unsupported: {pin['kind']}")
        if not ACTION_RE.fullmatch(pin["uses"]):
            raise ValueError(f"{prefix}.uses must identify an action/reusable workflow without @ref")
        if not SHA_RE.fullmatch(pin["commit"]):
            raise ValueError(f"{prefix}.commit must be a full 40-character Git commit SHA")
        if pin["status"] not in {"proposed", "approved"}:
            raise ValueError(f"{prefix}.status must be proposed or approved")
        if pin["status"] == "approved":
            approval = pin.get("approval")
            if not isinstance(approval, dict) or not approval.get("approved_by") or not approval.get("reference"):
                raise ValueError(f"{prefix}: approved pins require approval.approved_by and approval.reference")
        if pin["id"] in seen_ids:
            raise ValueError(f"duplicate pin id: {pin['id']}")
        if pin["uses"] in seen_uses:
            raise ValueError(f"duplicate pin target: {pin['uses']}")
        seen_ids.add(pin["id"])
        seen_uses.add(pin["uses"])
    return data


def collect_workflow_uses(workflow_dir: Path) -> list[dict]:
    found = []
    if not workflow_dir.exists():
        raise ValueError(f"workflow directory not found: {workflow_dir}")
    for path in sorted(workflow_dir.rglob("*")):
        if not path.is_file() or path.suffix.lower() not in {".yml", ".yaml"}:
            continue
        try:
            lines = path.read_text(encoding="utf-8").splitlines()
        except (OSError, UnicodeDecodeError) as exc:
            raise ValueError(f"cannot read workflow {path}: {exc}") from exc
        for number, line in enumerate(lines, 1):
            match = USES_RE.match(line)
            if not match:
                continue
            value = match.group(1).rstrip(",")
            try:
                display_path = str(path.relative_to(ROOT))
            except ValueError:
                display_path = str(path)
            if "@" not in value:
                found.append({"file": display_path, "line": number,
                              "uses": value, "ref": "", "target": value})
                continue
            target, ref = value.rsplit("@", 1)
            found.append({"file": display_path, "line": number,
                          "uses": value, "ref": ref, "target": target})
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
    if not ACTION_RE.fullmatch(args.uses):
        print("ERROR: --uses must be owner/repository[/path] without an @ref", file=sys.stderr)
        return 2
    if not SHA_RE.fullmatch(args.commit):
        print("ERROR: --commit must be a full 40-character Git commit SHA", file=sys.stderr)
        return 2
    if len(args.reason.strip()) < 8 or not args.actor.strip():
        print("ERROR: --reason (at least 8 characters) and --actor are required", file=sys.stderr)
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
    if not pin["version"].strip() or not ID_RE.fullmatch(pin["id"]):
        print("ERROR: --version must be non-empty and --id must use the canonical pin ID format", file=sys.stderr)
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
