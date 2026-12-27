#!/usr/bin/env python3
"""FSA Layout Engine: inspect and validate repositories against the FSA layout contract."""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

try:
    import yaml
except ImportError as exc:  # pragma: no cover - exercised by CLI environment
    raise SystemExit("fsa-layout-engine: PyYAML is required") from exc


class StrictSafeLoader(yaml.SafeLoader):
    """Safe YAML loader that rejects duplicate explicit mapping keys."""


def _construct_unique_mapping(loader, node, deep=False):
    # Check source keys before SafeLoader applies YAML merge semantics.
    seen = set()
    for key_node, _value_node in node.value:
        if key_node.tag == "tag:yaml.org,2002:merge":
            continue
        key = loader.construct_object(key_node, deep=deep)
        try:
            duplicate = key in seen
        except TypeError as exc:
            raise yaml.constructor.ConstructorError(
                "while constructing a mapping",
                node.start_mark,
                "found an unhashable mapping key",
                key_node.start_mark,
            ) from exc
        if duplicate:
            raise yaml.constructor.ConstructorError(
                "while constructing a mapping",
                node.start_mark,
                f"found duplicate key ({key!r})",
                key_node.start_mark,
            )
        seen.add(key)
    return yaml.SafeLoader.construct_mapping(loader, node, deep=deep)


StrictSafeLoader.add_constructor(
    yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG,
    _construct_unique_mapping,
)


REPO_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_MANIFEST = REPO_ROOT / "config" / "fsa-layout.yml"
EXPECTED_RELATIONSHIPS = {
    "fsa_managed", "fsa_mirrored", "fsa_imported", "fsa_template_consumer"
}
EXPECTED_ROLES = {"source", "mirror", "consumer"}


def _canonical_component_path(value: object, component_id: str) -> str:
    if (
        not isinstance(value, str)
        or not value
        or value.startswith("/")
        or re.match(r"^[A-Za-z]:", value)
        or "\\" in value
        or "\x00" in value
        or any(part in {"", ".", ".."} for part in value.split("/"))
    ):
        raise ValueError(
            f"{component_id}: path must stay inside the repository and use canonical POSIX separators"
        )
    return value


def load_manifest(path: Path) -> dict:
    try:
        data = yaml.load(path.read_text(encoding="utf-8"), Loader=StrictSafeLoader)
    except (OSError, UnicodeError, yaml.YAMLError) as exc:
        raise ValueError(f"cannot read layout manifest {path}: {exc}") from exc
    if not isinstance(data, dict):
        raise ValueError("layout manifest must be a YAML mapping")
    if data.get("schema_version") != "1.0":
        raise ValueError("unsupported or missing schema_version (expected 1.0)")
    if not isinstance(data.get("layout_id"), str) or not data["layout_id"].strip():
        raise ValueError("layout_id must be a non-empty string")
    if not isinstance(data.get("layout_version"), str) or not data["layout_version"].strip():
        raise ValueError("layout_version must be a non-empty string")

    vendor = data.get("vendor_identity")
    if (
        not isinstance(vendor, dict)
        or vendor.get("vendor_id") != "fsa.vendor.fork-sync-all"
        or vendor.get("vendor_version") != "1.0.0"
        or vendor.get("permanent") is not True
        or vendor.get("authority") != "Interested-Deving-1896/fork-sync-all"
        or data.get("authority") != vendor.get("authority")
    ):
        raise ValueError("canonical permanent FSA vendor identity is missing or mismatched")

    relationship_types = vendor.get("relationship_types")
    if (
        not isinstance(relationship_types, list)
        or any(not isinstance(item, str) for item in relationship_types)
        or len(relationship_types) != len(set(relationship_types))
        or set(relationship_types) != EXPECTED_RELATIONSHIPS
        or vendor.get("semantics") != "identity-and-provenance-only"
    ):
        raise ValueError("FSA vendor relationship classes or semantics are invalid")

    roles = data.get("roles")
    if not isinstance(roles, dict) or not EXPECTED_ROLES.issubset(roles):
        raise ValueError("layout manifest roles must define source, mirror, and consumer mappings")
    if any(not isinstance(name, str) or not isinstance(value, dict) for name, value in roles.items()):
        raise ValueError("each layout role must be a named mapping")

    components = data.get("components")
    if not isinstance(components, list) or not components:
        raise ValueError("layout manifest must define a non-empty components list")
    seen_ids, seen_paths = set(), set()
    for component in components:
        if not isinstance(component, dict):
            raise ValueError("each component must be a mapping")
        component_id = component.get("id")
        if not isinstance(component_id, str) or not component_id.strip():
            raise ValueError("each component requires a non-empty id")
        if component_id in seen_ids:
            raise ValueError(f"duplicate component id: {component_id}")
        seen_ids.add(component_id)

        component_path = _canonical_component_path(component.get("path"), component_id)
        if component_path in seen_paths:
            raise ValueError(f"duplicate component path: {component_path}")
        seen_paths.add(component_path)

        if not isinstance(component.get("required"), bool):
            raise ValueError(f"{component_id}: required must be boolean")
        component_roles = component.get("roles")
        if (
            not isinstance(component_roles, list)
            or not component_roles
            or any(not isinstance(role, str) or role not in roles for role in component_roles)
            or len(component_roles) != len(set(component_roles))
        ):
            raise ValueError(f"{component_id}: roles must be a non-empty list of unique declared roles")
    return data


def inspect_layout(root: Path, manifest: dict, role: str) -> dict:
    if role not in manifest.get("roles", {}):
        raise ValueError(f"unknown repository role: {role}")
    try:
        root = root.resolve(strict=True)
    except (OSError, RuntimeError) as exc:
        raise ValueError(f"repository root does not exist or cannot be resolved: {root}") from exc
    if not root.is_dir():
        raise ValueError(f"repository root is not a directory: {root}")

    components = []
    errors, warnings = [], []
    for item in manifest["components"]:
        if role not in item["roles"]:
            continue
        try:
            candidate = (root / item["path"]).resolve(strict=False)
            candidate.relative_to(root)
        except (OSError, RuntimeError, ValueError) as exc:
            raise ValueError(
                f"component path escapes repository root or cannot be resolved: {item['path']}"
            ) from exc
        present = candidate.exists()
        status = "present" if present else ("missing" if item["required"] else "optional-missing")
        components.append({
            "id": item["id"],
            "path": item["path"],
            "required": item["required"],
            "status": status,
        })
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
        "root": str(root),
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
