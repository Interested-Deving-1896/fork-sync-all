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


def validate_manifest(data: Any) -> list[str]:
    errors: list[str] = []
    if not isinstance(data, dict):
        return ["manifest root must be a JSON object"]
    if data.get("schema_version") != "1.0":
        errors.append("schema_version must be '1.0'")
    project = data.get("project")
    if not isinstance(project, dict) or not isinstance(project.get("id"), str) or not project["id"].strip():
        errors.append("project.id must be a non-empty string")
    source = data.get("source")
    if not isinstance(source, dict):
        errors.append("source must be an object")
    else:
        if not isinstance(source.get("repository"), str) or not source["repository"].strip():
            errors.append("source.repository must be a non-empty string")
        if not isinstance(source.get("head_sha"), str) or not SHA_RE.fullmatch(source["head_sha"]):
            errors.append("source.head_sha must be a full 40-64 character hexadecimal commit SHA")
    targets = data.get("targets")
    if not isinstance(targets, list) or not targets:
        errors.append("targets must be a non-empty array")
        return errors
    seen: set[str] = set()
    for index, target in enumerate(targets):
        prefix = f"targets[{index}]"
        if not isinstance(target, dict):
            errors.append(f"{prefix} must be an object")
            continue
        target_id = target.get("id")
        if not isinstance(target_id, str) or not target_id.strip():
            errors.append(f"{prefix}.id must be a non-empty string")
        elif target_id in seen:
            errors.append(f"duplicate target id: {target_id}")
        else:
            seen.add(target_id)
        for field in ("architecture", "os"):
            if not isinstance(target.get(field), str) or not target[field].strip():
                errors.append(f"{prefix}.{field} must be a non-empty string")
        if not isinstance(target.get("required"), bool):
            errors.append(f"{prefix}.required must be boolean")
        build = target.get("build")
        if not isinstance(build, dict):
            errors.append(f"{prefix}.build must be an object")
        else:
            if not isinstance(build.get("target"), str) or not build["target"].strip():
                errors.append(f"{prefix}.build.target must be a non-empty string")
            if build.get("strategy") not in {"native", "cross", "static"}:
                errors.append(f"{prefix}.build.strategy must be native, cross, or static")
        runtime = target.get("runtime")
        if not isinstance(runtime, dict):
            errors.append(f"{prefix}.runtime must be an object")
        else:
            if not isinstance(runtime.get("required"), bool):
                errors.append(f"{prefix}.runtime.required must be boolean")
            if runtime.get("strategy") not in {"native", "emulated", "virtualized", "device_lab", "none"}:
                errors.append(f"{prefix}.runtime.strategy is invalid")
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
                status, reason = "planned", None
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
