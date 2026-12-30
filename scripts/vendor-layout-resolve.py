#!/usr/bin/env python3
"""Resolve an FSA Vendor operation's Layout binding against a pinned manifest and evidence registry.

This is a local, read-only validation step. It performs no network access,
credential lookup, provider discovery, or mutation.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import datetime
from pathlib import Path
from typing import Any

import yaml

REPO_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_MANIFEST = REPO_ROOT / "config" / "fsa-layout.yml"
DEFAULT_EVIDENCE = REPO_ROOT / "config" / "vendor-layout-evidence.json"
RELATIONSHIP_AUTHORITY = {
    "fsa_managed": "fsa_canonical",
    "fsa_mirrored": "fsa_canonical",
    "fsa_imported": "external_provider",
    "fsa_template_consumer": "fsa_canonical",
}
RELATIONSHIP_DIRECTIONS = {
    "fsa_managed": {"to_vendor", "serve_as_vendor"},
    "fsa_mirrored": {"to_vendor", "serve_as_vendor"},
    "fsa_imported": {"from_vendor", "serve_as_vendor"},
    "fsa_template_consumer": {"to_vendor", "serve_as_vendor"},
}
SEMVER = re.compile(r"^[0-9]+\.[0-9]+\.[0-9]+$")


class UniqueKeyLoader(yaml.SafeLoader):
    """YAML loader that rejects duplicate keys and unsupported merge keys."""


def _construct_unique_mapping(loader: UniqueKeyLoader, node: yaml.MappingNode, deep: bool = False) -> dict:
    result = {}
    for key_node, value_node in node.value:
        if key_node.tag == "tag:yaml.org,2002:merge":
            raise yaml.constructor.ConstructorError(
                None, None, "YAML merge keys are not supported in the Layout manifest resolver",
                key_node.start_mark,
            )
        key = loader.construct_object(key_node, deep=deep)
        if not isinstance(key, (str, int, float, bool, type(None))):
            raise yaml.constructor.ConstructorError(
                None, None, "manifest mapping keys must be scalar", key_node.start_mark
            )
        if key in result:
            raise yaml.constructor.ConstructorError(
                None, None, f"duplicate manifest key {key!r}", key_node.start_mark
            )
        result[key] = loader.construct_object(value_node, deep=deep)
    return result


UniqueKeyLoader.add_constructor(
    yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG, _construct_unique_mapping
)


def _json_no_duplicates(pairs: list[tuple[str, Any]]) -> dict:
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate JSON key {key!r}")
        result[key] = value
    return result


def _read_json(path: Path, label: str, errors: list[str]) -> dict:
    try:
        value = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=_json_no_duplicates)
    except (OSError, UnicodeError, json.JSONDecodeError, ValueError) as exc:
        errors.append(f"{label} cannot be read as strict JSON: {exc}")
        return {}
    if not isinstance(value, dict):
        errors.append(f"{label} root must be an object")
        return {}
    return value


def _read_manifest(path: Path, errors: list[str]) -> dict:
    try:
        with path.open(encoding="utf-8") as handle:
            value = yaml.load(handle, Loader=UniqueKeyLoader)
    except (OSError, UnicodeError, yaml.YAMLError) as exc:
        errors.append(f"Layout manifest cannot be read safely: {exc}")
        return {}
    if not isinstance(value, dict):
        errors.append("Layout manifest root must be a mapping")
        return {}
    return value


def _nonempty(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _component_index(manifest: dict, errors: list[str]) -> tuple[dict[str, dict], dict[str, dict]]:
    by_id: dict[str, dict] = {}
    by_path: dict[str, dict] = {}
    components = manifest.get("components")
    if not isinstance(components, list) or not components:
        errors.append("Layout manifest components must be a non-empty list")
        return by_id, by_path
    for index, component in enumerate(components):
        prefix = f"Layout manifest components[{index}]"
        if not isinstance(component, dict):
            errors.append(f"{prefix} must be a mapping")
            continue
        component_id, path = component.get("id"), component.get("path")
        if not _nonempty(component_id) or not _nonempty(path):
            errors.append(f"{prefix} requires non-empty id and path")
            continue
        if path.startswith("/") or re.match(r"^[A-Za-z]:", path) or "\\" in path or any(part in {"", ".", ".."} for part in path.split("/")):
            errors.append(f"{prefix} path is not a canonical repository-relative path")
            continue
        if component_id in by_id:
            errors.append(f"Layout manifest contains duplicate component id {component_id!r}")
            continue
        if path in by_path:
            errors.append(f"Layout manifest contains duplicate component path {path!r}")
            continue
        by_id[component_id] = component
        by_path[path] = component
    return by_id, by_path


def _valid_timestamp(value: Any) -> bool:
    if not _nonempty(value):
        return False
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return False
    return parsed.tzinfo is not None and parsed.utcoffset() is not None


def resolve_binding(operation: Any, manifest: dict, registry: dict) -> list[str]:
    errors: list[str] = []
    if not isinstance(operation, dict):
        return ["operation root must be an object"]
    binding = operation.get("layout_binding")
    if not isinstance(binding, dict):
        return ["operation.layout_binding must be an object"]

    vendor = manifest.get("vendor_identity")
    if not isinstance(vendor, dict):
        errors.append("Layout manifest vendor_identity must be a mapping")
        vendor = {}
    expected = {
        "vendor_id": vendor.get("vendor_id"),
        "layout_id": manifest.get("layout_id"),
        "schema_version": manifest.get("schema_version"),
        "layout_version": manifest.get("layout_version"),
    }
    if expected["schema_version"] != "1.0":
        errors.append("canonical Layout manifest schema_version must be '1.0'")
    if not _nonempty(expected["layout_version"]) or not SEMVER.fullmatch(expected["layout_version"]):
        errors.append("canonical Layout manifest layout_version must be semantic version X.Y.Z")
    for field, value in expected.items():
        if not _nonempty(value) or binding.get(field) != value:
            errors.append(f"layout_binding.{field} does not match the canonical Layout manifest")

    relationship = binding.get("relationship")
    if not isinstance(relationship, str) or relationship not in RELATIONSHIP_AUTHORITY:
        errors.append("layout_binding.relationship is not a supported FSA relationship")
    else:
        supported = vendor.get("relationship_types", [])
        if not isinstance(supported, list) or relationship not in supported:
            errors.append("Layout manifest does not declare the bound relationship type")
        direction = operation.get("direction")
        if not isinstance(direction, str) or direction not in RELATIONSHIP_DIRECTIONS[relationship]:
            errors.append("operation direction is incompatible with the Layout relationship")
        authority = operation.get("authority")
        if not isinstance(authority, dict) or authority.get("system") != RELATIONSHIP_AUTHORITY[relationship]:
            errors.append("operation authority does not match the Layout relationship")

    by_id, by_path = _component_index(manifest, errors)
    scope = binding.get("component_scope")
    resolved_scope: list[str] = []
    if not isinstance(scope, list) or not scope:
        errors.append("layout_binding.component_scope must be a non-empty list")
    else:
        seen = set()
        for item in scope:
            if not _nonempty(item):
                errors.append("layout_binding.component_scope entries must be non-empty strings")
                continue
            if item in seen:
                errors.append(f"layout_binding.component_scope contains duplicate {item!r}")
                continue
            seen.add(item)
            component = by_id.get(item) or by_path.get(item)
            if component is None:
                errors.append(f"layout scope {item!r} is not declared by the canonical Layout manifest")
            else:
                component_id = component["id"]
                if component_id in resolved_scope:
                    errors.append(
                        f"layout_binding.component_scope resolves more than once to component {component_id!r}"
                    )
                else:
                    resolved_scope.append(component_id)

    registry_expected = {
        "vendor_id": expected["vendor_id"],
        "layout_id": expected["layout_id"],
        "schema_version": expected["schema_version"],
        "layout_version": expected["layout_version"],
    }
    for field, value in registry_expected.items():
        if registry.get(field) != value:
            errors.append(f"evidence registry {field} does not match the canonical Layout manifest")

    records = registry.get("records")
    if not isinstance(records, list):
        errors.append("evidence registry records must be a list")
        records = []
    evidence_ref = binding.get("evidence_ref")
    matches = [
        record for record in records
        if isinstance(record, dict) and record.get("evidence_ref") == evidence_ref
    ]
    if len(matches) != 1:
        errors.append("layout_binding.evidence_ref must resolve to exactly one registry record")
    else:
        record = matches[0]
        if record.get("status") != "verified":
            errors.append("relationship evidence record is not marked verified")
        if record.get("relationship") != relationship:
            errors.append("relationship evidence does not match layout_binding.relationship")
        if record.get("authority") != RELATIONSHIP_AUTHORITY.get(relationship):
            errors.append("relationship evidence authority does not match the Layout relationship")
        if not _nonempty(record.get("reviewed_by")) or not _valid_timestamp(record.get("reviewed_at")):
            errors.append("verified relationship evidence requires reviewer identity and timezone-aware timestamp")
        if not _nonempty(record.get("evidence_uri")):
            errors.append("verified relationship evidence requires an evidence_uri")
        evidence_scope = record.get("component_scope")
        if not isinstance(evidence_scope, list) or not all(_nonempty(item) for item in evidence_scope):
            errors.append("relationship evidence component_scope must be a list of component IDs")
        else:
            if len(evidence_scope) != len(set(evidence_scope)):
                errors.append("relationship evidence component_scope contains duplicate component IDs")
            if not set(resolved_scope).issubset(set(evidence_scope)):
                errors.append("relationship evidence does not cover the complete resolved component scope")
            if any(item not in by_id for item in evidence_scope):
                errors.append("relationship evidence contains a component outside the canonical Layout manifest")
    return errors


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("operation", type=Path, help="Vendor operation JSON file")
    parser.add_argument("--layout-manifest", type=Path, default=DEFAULT_MANIFEST)
    parser.add_argument("--evidence-registry", type=Path, default=DEFAULT_EVIDENCE)
    args = parser.parse_args()

    errors: list[str] = []
    operation = _read_json(args.operation, "Operation", errors)
    manifest = _read_manifest(args.layout_manifest, errors)
    registry = _read_json(args.evidence_registry, "Evidence registry", errors)
    if not errors:
        errors.extend(resolve_binding(operation, manifest, registry))
    if errors:
        print(f"vendor-layout-resolve: rejected ({len(errors)} error(s))", file=sys.stderr)
        for error in errors:
            print(f"  - {error}", file=sys.stderr)
        return 1
    print("vendor-layout-resolve: Layout binding and relationship evidence verified")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
