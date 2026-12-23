#!/usr/bin/env python3
"""Validate the machine-readable Full Pipeline workflow-role and dispatch contract."""

from __future__ import annotations

import argparse
from pathlib import Path
import re
import sys

import yaml

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_REGISTRY = ROOT / "config/full-pipeline-workflow-roles.yml"
ALLOWED_ROLES = {
    "lifecycle_coordinator", "required_stage", "conditional_stage",
    "main_operation", "emergency_entrypoint", "recovery_support",
    "observability", "template",
}
DISPATCH_PATTERNS = (
    re.compile(r"(?:flush-stage-dispatch|dispatch-and-wait)\.sh\s+([A-Za-z0-9_.-]+)\s+[0-9]+"),
    re.compile(r"gh workflow run\s+([A-Za-z0-9_.-]+)"),
)


def fail(message: str) -> None:
    print(f"[full-pipeline-contract] {message}", file=sys.stderr)
    raise SystemExit(1)


def validate_registry(registry: dict, root: Path = ROOT) -> list[str]:
    errors: list[str] = []
    workflows = registry.get("workflows") if isinstance(registry, dict) else None
    if not isinstance(registry, dict) or registry.get("version") != 1:
        return ["registry must be a mapping with version: 1"]
    if registry.get("group") != "Full Pipeline":
        errors.append("group must be 'Full Pipeline'")
    if not isinstance(workflows, dict) or not workflows:
        return errors + ["workflows must be a non-empty mapping"]
    declared_roles = set(registry.get("roles", []))
    if declared_roles != ALLOWED_ROLES:
        errors.append("roles must declare the complete supported role vocabulary")

    workflow_dir = root / ".github/workflows"
    for filename, item in workflows.items():
        if not isinstance(filename, str) or not filename.endswith((".yml", ".yaml")):
            errors.append(f"{filename!r}: workflow key must be a YAML workflow filename")
            continue
        if not isinstance(item, dict):
            errors.append(f"{filename}: entry must be a mapping")
            continue
        if item.get("role") not in ALLOWED_ROLES:
            errors.append(f"{filename}: invalid role {item.get('role')!r}")
        if not isinstance(item.get("entrypoint"), bool):
            errors.append(f"{filename}: entrypoint must be boolean")
        dispatches = item.get("dispatches")
        if not isinstance(dispatches, list) or any(not isinstance(x, str) for x in dispatches):
            errors.append(f"{filename}: dispatches must be a list of workflow filenames")
            continue
        if len(dispatches) != len(set(dispatches)):
            errors.append(f"{filename}: duplicate dispatch target")
        if item.get("role") in {"emergency_entrypoint", "recovery_support", "observability", "template"} and dispatches:
            errors.append(f"{filename}: support/recovery/template roles must not declare lifecycle dispatches")
        path = workflow_dir / filename
        if not path.is_file():
            errors.append(f"{filename}: workflow file does not exist")
            continue
        text = path.read_text()
        actual = {target for pattern in DISPATCH_PATTERNS for target in pattern.findall(text)}
        missing = sorted(set(dispatches) - actual)
        if missing:
            errors.append(f"{filename}: registry dispatches not found in workflow source: {', '.join(missing)}")
        unregistered = sorted(actual - set(dispatches))
        if unregistered:
            errors.append(f"{filename}: runtime dispatches missing from registry: {', '.join(unregistered)}")
        for target in dispatches:
            if target not in workflows:
                # Child workflows outside the group are valid, but must exist.
                if not (workflow_dir / target).is_file():
                    errors.append(f"{filename}: dispatch target {target} is not registered and does not exist")
    return errors


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--registry", type=Path, default=DEFAULT_REGISTRY)
    args = parser.parse_args()
    try:
        registry = yaml.safe_load(args.registry.read_text())
    except (OSError, yaml.YAMLError) as exc:
        fail(f"cannot load registry: {exc}")
    errors = validate_registry(registry)
    if errors:
        fail("\n  " + "\n  ".join(errors))
    print(f"Validated Full Pipeline role registry: {len(registry['workflows'])} workflows")


if __name__ == "__main__":
    main()
