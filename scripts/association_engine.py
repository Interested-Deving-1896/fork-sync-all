#!/usr/bin/env python3
"""Deterministic, offline association validation for FSA evidence records.

This tool validates supplied association snapshots only. It does not discover
provider data, infer authority, access networks, or mutate repositories.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any, Mapping

_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:/-]{2,199}$")
_STATES = {"declared", "observed", "inferred", "verified", "disputed", "stale", "revoked"}
_TYPES = {
    "contains", "depends_on", "implements", "tracks", "produced_by",
    "validated_by", "derived_from", "mirrors", "supersedes", "related_to",
}


def validate_associations(document: Mapping[str, Any]) -> dict[str, Any]:
    """Return stable diagnostics without upgrading association trust states."""
    entities = document.get("entities", [])
    associations = document.get("associations", [])
    errors: list[dict[str, str]] = []
    warnings: list[dict[str, str]] = []
    if not isinstance(entities, list) or not isinstance(associations, list):
        raise ValueError("entities and associations must be arrays")

    entity_ids: set[str] = set()
    for index, entity in enumerate(entities):
        if not isinstance(entity, dict):
            errors.append({"code": "ENTITY_INVALID", "path": f"entities[{index}]"})
            continue
        entity_id = entity.get("id")
        if not isinstance(entity_id, str) or not _ID.fullmatch(entity_id):
            errors.append({"code": "ENTITY_ID_INVALID", "path": f"entities[{index}].id"})
        elif entity_id in entity_ids:
            errors.append({"code": "ENTITY_ID_DUPLICATE", "path": f"entities[{index}].id"})
        else:
            entity_ids.add(entity_id)

    seen: set[tuple[str, str, str]] = set()
    graph: dict[str, list[str]] = {}
    valid_count = 0
    for index, assoc in enumerate(associations):
        path = f"associations[{index}]"
        if not isinstance(assoc, dict):
            errors.append({"code": "ASSOCIATION_INVALID", "path": path})
            continue
        source, target = assoc.get("source_id"), assoc.get("target_id")
        relation, state = assoc.get("relation"), assoc.get("state")
        if source not in entity_ids:
            errors.append({"code": "SOURCE_DANGLING", "path": path})
        if target not in entity_ids:
            errors.append({"code": "TARGET_DANGLING", "path": path})
        if relation not in _TYPES:
            errors.append({"code": "RELATION_UNSUPPORTED", "path": path})
        if state not in _STATES:
            errors.append({"code": "STATE_UNSUPPORTED", "path": path})
        if source == target:
            errors.append({"code": "SELF_REFERENCE", "path": path})
        if isinstance(source, str) and isinstance(target, str) and isinstance(relation, str):
            key = (source, relation, target)
            if key in seen:
                warnings.append({"code": "DUPLICATE_ASSOCIATION", "path": path})
            seen.add(key)
            if relation == "depends_on" and source in entity_ids and target in entity_ids:
                graph.setdefault(source, []).append(target)
        if not assoc.get("provenance"):
            warnings.append({"code": "PROVENANCE_MISSING", "path": path})
        if state == "inferred":
            warnings.append({"code": "INFERENCE_NOT_VERIFICATION", "path": path})
        if source in entity_ids and target in entity_ids and relation in _TYPES and state in _STATES:
            valid_count += 1

    # Detect dependency cycles; other relationship types are not assumed acyclic.
    visiting: set[str] = set()
    visited: set[str] = set()
    cycle_nodes: set[str] = set()

    def visit(node: str, stack: list[str]) -> None:
        if node in visiting:
            cycle_nodes.update(stack[stack.index(node):])
            return
        if node in visited:
            return
        visiting.add(node)
        stack.append(node)
        for child in graph.get(node, []):
            visit(child, stack)
        stack.pop()
        visiting.remove(node)
        visited.add(node)

    for node in sorted(graph):
        visit(node, [])
    if cycle_nodes:
        errors.append({"code": "DEPENDENCY_CYCLE", "path": ",".join(sorted(cycle_nodes))})

    return {
        "schema_version": "1.0",
        "valid": not errors,
        "entity_count": len(entities),
        "association_count": len(associations),
        "structurally_valid_association_count": valid_count,
        "errors": errors,
        "warnings": warnings,
        "trust_policy": {
            "inferred_promoted": False,
            "verified_granted": False,
            "authority_selected": False,
            "provider_discovery_performed": False,
        },
        "execution": {"network_accessed": False, "mutation_enabled": False},
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", help="JSON association snapshot")
    parser.add_argument("--output")
    args = parser.parse_args()
    try:
        source = json.loads(Path(args.input).read_text(encoding="utf-8"))
        report = validate_associations(source)
        rendered = json.dumps(report, indent=2, sort_keys=True) + "\n"
    except (OSError, json.JSONDecodeError, ValueError) as exc:
        print(f"association-engine: rejected: {exc}", file=sys.stderr)
        return 1
    if args.output:
        Path(args.output).write_text(rendered, encoding="utf-8")
    else:
        sys.stdout.write(rendered)
    return 0 if report["valid"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
