#!/usr/bin/env python3
"""FSA Layout Engine: inspect and validate repositories against the FSA layout contract."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

try:
    import yaml
except ImportError as exc:  # pragma: no cover - exercised by CLI environment
    raise SystemExit("fsa-layout-engine: PyYAML is required") from exc

REPO_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_MANIFEST = REPO_ROOT / "config" / "fsa-layout.yml"


def load_manifest(path: Path) -> dict:
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError) as exc:
        raise ValueError(f"cannot read layout manifest {path}: {exc}") from exc
    if not isinstance(data, dict):
        raise ValueError("layout manifest must be a YAML mapping")
    if data.get("schema_version") != "1.0":
        raise ValueError("unsupported or missing schema_version (expected 1.0)")
    vendor = data.get("vendor_identity")
    expected_relationships = {"fsa_managed", "fsa_mirrored", "fsa_imported", "fsa_template_consumer"}
    if not isinstance(vendor, dict) or vendor.get("vendor_id") != "fsa.vendor.fork-sync-all" or vendor.get("vendor_version") != "1.0.0" or vendor.get("permanent") is not True or vendor.get("authority") != "Interested-Deving-1896/fork-sync-all":
        raise ValueError("canonical permanent FSA vendor identity is missing or mismatched")
    relationship_types = vendor.get("relationship_types")
    if not isinstance(relationship_types, list) or set(relationship_types) != expected_relationships or vendor.get("semantics") != "identity-and-provenance-only":
        raise ValueError("FSA vendor relationship classes or semantics are invalid")
    if not isinstance(data.get("components"), list) or not data["components"]:
        raise ValueError("layout manifest must define a non-empty components list")
    seen = set()
    for component in data["components"]:
        if not isinstance(component, dict):
            raise ValueError("each component must be a mapping")
        component_id, component_path = component.get("id"), component.get("path")
        if not isinstance(component_id, str) or not component_id:
            raise ValueError("each component requires a non-empty id")
        if component_id in seen:
            raise ValueError(f"duplicate component id: {component_id}")
        seen.add(component_id)
        if not isinstance(component_path, str) or not component_path:
            raise ValueError(f"{component_id}: path must be a non-empty string")
        candidate = Path(component_path)
        if candidate.is_absolute() or ".." in candidate.parts:
            raise ValueError(f"{component_id}: path must stay inside the repository")
        if not isinstance(component.get("required"), bool):
            raise ValueError(f"{component_id}: required must be boolean")
        if not isinstance(component.get("roles"), list) or not component["roles"]:
            raise ValueError(f"{component_id}: roles must be a non-empty list")
    return data


def inspect_layout(root: Path, manifest: dict, role: str) -> dict:
    if role not in manifest.get("roles", {}):
        raise ValueError(f"unknown repository role: {role}")
    components = []
    errors, warnings = [], []
    for item in manifest["components"]:
        if role not in item["roles"]:
            continue
        present = (root / item["path"]).exists()
        status = "present" if present else ("missing" if item["required"] else "optional-missing")
        components.append({"id": item["id"], "path": item["path"], "required": item["required"], "status": status})
        if not present and item["required"]:
            errors.append(f"required component missing: {item['path']}")
        elif not present:
            warnings.append(f"optional component absent: {item['path']}")
    return {
        "layout_id": manifest.get("layout_id"),
        "vendor_identity": manifest["vendor_identity"],
        "layout_version": manifest.get("layout_version"),
        "schema_version": manifest["schema_version"],
        "role": role,
        "root": str(root.resolve()),
        "valid": not errors,
        "components": components,
        "errors": errors,
        "warnings": warnings,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("validate", "inspect"), nargs="?", default="validate")
    parser.add_argument("--root", type=Path, default=REPO_ROOT, help="repository root to inspect")
    parser.add_argument("--manifest", type=Path, default=DEFAULT_MANIFEST)
    parser.add_argument("--role", choices=("source", "mirror", "consumer"), default="source")
    parser.add_argument("--format", choices=("text", "json"), default="text")
    args = parser.parse_args()
    try:
        manifest = load_manifest(args.manifest)
        result = inspect_layout(args.root, manifest, args.role)
    except ValueError as exc:
        print(f"fsa-layout-engine: {exc}", file=sys.stderr)
        return 2
    if args.format == "json":
        print(json.dumps(result, indent=2, sort_keys=True))
    else:
        print(f"FSA layout {result['layout_version']} ({args.role}): {'VALID' if result['valid'] else 'INVALID'}")
        for component in result["components"]:
            print(f"  {component['status']:16} {component['path']}")
        for message in result["warnings"]:
            print(f"WARNING: {message}")
        for message in result["errors"]:
            print(f"ERROR: {message}")
    return 0 if result["valid"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
