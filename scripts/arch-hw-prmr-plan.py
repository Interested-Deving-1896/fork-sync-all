#!/usr/bin/env python3
"""Build a deterministic, non-executing architecture/hardware PR/MR plan.

The planner reads only local JSON inputs. It does not call a forge, inspect the
host, invoke compilers/emulators, access devices, or execute builds/tests.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

KNOWN_ARCHES = {
    "x86_64", "aarch64", "armv7", "armel", "riscv32", "riscv64",
    "ppc64le", "s390x", "loongarch64", "i686",
}
ALIASES = {
    "amd64": "x86_64", "x86-64": "x86_64", "x64": "x86_64",
    "arm64": "aarch64", "armv8": "aarch64",
    "armhf": "armv7", "armv7l": "armv7",
    "ppc64el": "ppc64le", "powerpc64le": "ppc64le",
    "loong64": "loongarch64", "loong64el": "loongarch64",
    "i386": "i686", "i486": "i686", "i586": "i686",
}
SHA_RE = re.compile(r"^[a-fA-F0-9]{40,64}$")


def load_json(path: str) -> Any:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def validate_json_schema(data: Any, schema: dict[str, Any], path: str = "$") -> list[str]:
    """Validate the schema keyword subset used by the checked-in Draft 2020-12 schema.

    This keeps the planner dependency-free while enforcing every keyword currently
    present in the manifest schema. Unsupported schema keywords fail closed.
    """
    errors: list[str] = []
    supported = {
        "$schema", "$id", "title", "description", "type", "additionalProperties",
        "required", "properties", "items", "const", "enum", "pattern",
        "minLength", "maxLength", "minItems", "uniqueItems",
    }
    unknown = set(schema) - supported
    if unknown:
        return [f"{path}: unsupported schema keyword(s): {', '.join(sorted(unknown))}"]

    expected_type = schema.get("type")
    if expected_type is not None:
        choices = expected_type if isinstance(expected_type, list) else [expected_type]
        def matches(kind: str) -> bool:
            if kind == "object":
                return isinstance(data, dict)
            if kind == "array":
                return isinstance(data, list)
            if kind == "string":
                return isinstance(data, str)
            if kind == "integer":
                return isinstance(data, int) and not isinstance(data, bool)
            if kind == "number":
                return isinstance(data, (int, float)) and not isinstance(data, bool)
            if kind == "boolean":
                return isinstance(data, bool)
            if kind == "null":
                return data is None
            return False
        if not any(matches(kind) for kind in choices):
            return [f"{path}: expected type {' or '.join(choices)}"]

    if "const" in schema and data != schema["const"]:
        errors.append(f"{path}: must equal {schema['const']!r}")
    if "enum" in schema and data not in schema["enum"]:
        errors.append(f"{path}: must be one of {schema['enum']!r}")

    if isinstance(data, str):
        if len(data) < schema.get("minLength", 0):
            errors.append(f"{path}: string is shorter than minLength")
        if len(data) > schema.get("maxLength", float("inf")):
            errors.append(f"{path}: string exceeds maxLength")
        if "pattern" in schema and re.search(schema["pattern"], data) is None:
            errors.append(f"{path}: string does not match required pattern")

    if isinstance(data, list):
        if len(data) < schema.get("minItems", 0):
            errors.append(f"{path}: array has fewer than minItems")
        if schema.get("uniqueItems"):
            seen_items: set[str] = set()
            for item in data:
                marker = json.dumps(item, sort_keys=True, separators=(",", ":"))
                if marker in seen_items:
                    errors.append(f"{path}: array items must be unique")
                    break
                seen_items.add(marker)
        item_schema = schema.get("items")
        if item_schema:
            for index, item in enumerate(data):
                errors.extend(validate_json_schema(item, item_schema, f"{path}[{index}]"))

    if isinstance(data, dict):
        for required in schema.get("required", []):
            if required not in data:
                errors.append(f"{path}.{required}: required property is missing")
        properties = schema.get("properties", {})
        if schema.get("additionalProperties") is False:
            for key in sorted(set(data) - set(properties)):
                errors.append(f"{path}.{key}: additional property is not allowed")
        for key, value in data.items():
            if key in properties:
                errors.extend(validate_json_schema(value, properties[key], f"{path}.{key}"))
            elif schema.get("additionalProperties") is not False:
                additional = schema.get("additionalProperties")
                if isinstance(additional, dict):
                    errors.extend(validate_json_schema(value, additional, f"{path}.{key}"))
    return errors


def validate_manifest(data: Any) -> list[str]:
    schema_path = Path(__file__).resolve().parents[1] / "schema" / "architecture-hardware-target-manifest.schema.json"
    try:
        schema = json.loads(schema_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        return [f"cannot load manifest schema: {exc}"]
    errors = validate_json_schema(data, schema)
    if not isinstance(data, dict):
        return errors

    # Semantic invariant not expressible by the current schema: target IDs are unique.
    targets = data.get("targets")
    if isinstance(targets, list):
        seen: set[str] = set()
        for index, target in enumerate(targets):
            if not isinstance(target, dict):
                continue
            target_id = target.get("id")
            if isinstance(target_id, str):
                if target_id in seen:
                    errors.append(f"targets[{index}].id: duplicate target id {target_id!r}")
                seen.add(target_id)
    return errors


def normalize_arch(value: str) -> str:
    key = value.strip().lower().replace(" ", "")
    return ALIASES.get(key, key)


def load_capabilities(data: Any) -> tuple[list[dict[str, Any]], list[str]]:
    if not isinstance(data, dict) or not isinstance(data.get("targets"), list):
        return [], ["capability snapshot must contain a targets array"]
    errors: list[str] = []
    for index, item in enumerate(data["targets"]):
        if not isinstance(item, dict):
            errors.append(f"capabilities.targets[{index}] must be an object")
            continue
        for field in ("architecture", "os", "build_modes", "runtime_modes"):
            if field not in item:
                errors.append(f"capabilities.targets[{index}].{field} is required")
        for field in ("build_modes", "runtime_modes", "hardware"):
            if field in item and (not isinstance(item[field], list) or not all(isinstance(v, str) for v in item[field])):
                errors.append(f"capabilities.targets[{index}].{field} must be an array of strings")
    return data["targets"], errors


def build_plan(manifest: dict[str, Any], capabilities: list[dict[str, Any]] | None) -> dict[str, Any]:
    planned = []
    for target in sorted(manifest["targets"], key=lambda item: item["id"]):
        arch = normalize_arch(target["architecture"])
        build = target["build"]
        runtime = target["runtime"]
        reason = None
        status = "unresolved"
        matched_runner = None
        if arch not in KNOWN_ARCHES:
            status, reason = "unsupported", "architecture alias is not recognized by this planner; extend the canonical target vocabulary"
        elif capabilities is not None:
            requested_hw = set(target.get("hardware", {}).get("cpu_features", []))
            requested_hw.update(target.get("hardware", {}).get("gpu", []))
            requested_hw.update(target.get("hardware", {}).get("npu", []))
            requested_hw.update(target.get("hardware", {}).get("devices", []))
            for runner in capabilities:
                if normalize_arch(str(runner.get("architecture", ""))) != arch:
                    continue
                if str(runner.get("os", "")).lower() != target["os"].lower():
                    continue
                if target.get("abi") and runner.get("abi") != target.get("abi"):
                    continue
                modes = set(runner.get("build_modes", []))
                runtime_modes = set(runner.get("runtime_modes", []))
                if build["strategy"] not in modes:
                    continue
                if runtime["required"] and runtime["strategy"] not in runtime_modes:
                    continue
                if not requested_hw.issubset(set(runner.get("hardware", []))):
                    continue
                matched_runner = runner.get("runner_id", "unidentified-runner")
                status, reason = "unverified", "matching local capability snapshot is untrusted and has no verified issuer, signature, or freshness proof"
                matched_runner = None
                break
            if matched_runner is None and reason is None:
                status, reason = "unavailable", "no capability-attested runner matches architecture, OS, ABI, build/runtime strategy, and hardware requirements"
        if runtime["strategy"] == "device_lab":
            status = "unavailable"
            reason = "device-lab execution is not enabled by the read-only planner; separate authorization and isolated adapter are required"
            matched_runner = None
        planned.append({
            "id": target["id"],
            "declared_architecture": target["architecture"],
            "architecture": arch,
            "os": target["os"],
            "abi": target.get("abi"),
            "libc": target.get("libc"),
            "build_target": build["target"],
            "build_strategy": build["strategy"],
            "runtime_required": runtime["required"],
            "runtime_strategy": runtime["strategy"],
            "required": target["required"],
            "hardware_requirements": target.get("hardware", {}),
            "status": status,
            "runner_id": matched_runner,
            "reason": reason,
            "execution_performed": False,
        })
    return {
        "schema_version": "1.0",
        "engine": "agnostic-architecture-hardware-prmr",
        "project": manifest["project"],
        "source": manifest["source"],
        "mode": "plan",
        "execution_enabled": False,
        "status": "planned",
        "summary": {
            "target_count": len(planned),
            "required_count": sum(1 for item in planned if item["required"]),
            "planned_count": sum(1 for item in planned if item["status"] == "planned"),
            "unverified_count": sum(1 for item in planned if item["status"] == "unverified"),
            "unresolved_count": sum(1 for item in planned if item["status"] == "unresolved"),
            "unavailable_count": sum(1 for item in planned if item["status"] == "unavailable"),
            "unsupported_count": sum(1 for item in planned if item["status"] == "unsupported"),
        },
        "targets": planned,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", help="Path to architecture/hardware target manifest JSON")
    parser.add_argument("--capabilities", help="Optional runner capability snapshot JSON")
    parser.add_argument("--output", help="Optional output path for the plan JSON")
    args = parser.parse_args()
    try:
        manifest = load_json(args.manifest)
        capabilities = load_json(args.capabilities) if args.capabilities else None
    except (OSError, json.JSONDecodeError) as exc:
        print(f"arch-hw-plan: cannot read input: {exc}", file=sys.stderr)
        return 2
    errors = validate_manifest(manifest)
    if args.capabilities:
        _, capability_errors = load_capabilities(capabilities)
        errors.extend(capability_errors)
    if errors:
        print(f"arch-hw-plan: rejected ({len(errors)} validation error(s))", file=sys.stderr)
        for error in errors:
            print(f"  - {error}", file=sys.stderr)
        return 1
    plan = build_plan(manifest, capabilities["targets"] if capabilities is not None else None)
    rendered = json.dumps(plan, indent=2, sort_keys=True) + "\n"
    if args.output:
        Path(args.output).write_text(rendered, encoding="utf-8")
    else:
        sys.stdout.write(rendered)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
