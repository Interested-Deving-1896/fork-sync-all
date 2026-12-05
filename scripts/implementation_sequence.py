#!/usr/bin/env python3
"""Build a deterministic, read-only implementation sequence from a supplied snapshot.

The evaluator consumes canonical graph/workstream snapshots; it does not own or
persist a graph, queue, scheduler, authorization decision, or execution state.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

SCHEMA_VERSION = 1
SATISFIED_STATES = {"implemented", "registered", "integrated", "activated", "verified"}
CANDIDATE_STATES = {"accepted", "planned"}
VALID_STATES = {
    "requested", "assessed", "accepted", "deferred", "rejected", "planned",
    "authorized", "dispatched", "started", "implemented", "registered",
    "integrated", "activated", "verified", "blocked",
}


def evaluate(snapshot: Any) -> dict[str, Any]:
    errors: list[str] = []
    if not isinstance(snapshot, dict):
        return {"schema_version": SCHEMA_VERSION, "status": "invalid", "errors": ["snapshot must be an object"], "waves": [], "items": []}
    if snapshot.get("schema_version") != SCHEMA_VERSION:
        errors.append("schema_version must be integer 1")
    items = snapshot.get("items")
    if not isinstance(items, list):
        errors.append("items must be an array")
        items = []
    indexed: dict[str, dict[str, Any]] = {}
    for i, item in enumerate(items):
        if not isinstance(item, dict):
            errors.append(f"items[{i}] must be an object")
            continue
        item_id = item.get("id")
        if not isinstance(item_id, str) or not item_id.strip():
            errors.append(f"items[{i}].id must be a non-empty string")
            continue
        if item_id in indexed:
            errors.append(f"duplicate item id: {item_id}")
            continue
        indexed[item_id] = item
        if not isinstance(item.get("owner"), str) or not item.get("owner", "").strip():
            errors.append(f"item {item_id} has no accountable owner")
        if item.get("state") not in VALID_STATES:
            errors.append(f"item {item_id} has an unknown lifecycle state")
        deps = item.get("depends_on", [])
        if not isinstance(deps, list) or any(not isinstance(x, str) or not x for x in deps):
            errors.append(f"item {item_id}.depends_on must be an array of non-empty IDs")
        elif len(deps) != len(set(deps)):
            errors.append(f"item {item_id}.depends_on contains duplicates")
        refs = item.get("source_refs", [])
        if not isinstance(refs, list) or any(not isinstance(x, str) or not x.strip() for x in refs):
            errors.append(f"item {item_id}.source_refs must be an array of non-empty source references")
    if errors:
        return {"schema_version": SCHEMA_VERSION, "status": "invalid", "errors": sorted(set(errors)), "waves": [], "items": []}

    for item_id, item in indexed.items():
        for dep in item.get("depends_on", []):
            if dep not in indexed:
                errors.append(f"item {item_id} references missing prerequisite: {dep}")
    if errors:
        return {"schema_version": SCHEMA_VERSION, "status": "blocked", "errors": sorted(errors), "waves": [], "items": []}

    # Kahn layers preserve independent parallel work and deterministic ordering.
    remaining = {
        item_id: {dep for dep in item.get("depends_on", []) if indexed[dep].get("state") not in SATISFIED_STATES}
        for item_id, item in indexed.items()
        if item.get("state") in CANDIDATE_STATES
    }
    # Dependencies on unfinished items outside the candidate set cannot be planned through.
    for item_id in list(remaining):
        for dep in indexed[item_id].get("depends_on", []):
            if indexed[dep].get("state") not in SATISFIED_STATES and dep not in remaining:
                errors.append(f"item {item_id} is blocked by prerequisite {dep} in state {indexed[dep].get('state')}")
    if errors:
        return {"schema_version": SCHEMA_VERSION, "status": "blocked", "errors": sorted(errors), "waves": [], "items": []}

    waves: list[list[str]] = []
    unresolved = {k: set(v) for k, v in remaining.items()}
    emitted: set[str] = set()
    while unresolved:
        ready = sorted(k for k, deps in unresolved.items() if deps <= emitted)
        if not ready:
            cycle_nodes = sorted(unresolved)
            return {
                "schema_version": SCHEMA_VERSION, "status": "blocked",
                "errors": ["dependency cycle detected among: " + ", ".join(cycle_nodes)],
                "waves": waves, "items": [],
            }
        waves.append(ready)
        emitted.update(ready)
        for key in ready:
            unresolved.pop(key)

    source_revisions = snapshot.get("source_revisions")
    if (
        not isinstance(source_revisions, dict)
        or not source_revisions
        or any(
            not isinstance(source_id, str) or not source_id.strip()
            or not isinstance(revision, str) or not revision.strip()
            for source_id, revision in source_revisions.items()
        )
    ):
        source_revisions = {}
        errors.append("source_revisions must be a non-empty object mapping source IDs to exact, non-empty revisions")
    stale = snapshot.get("stale_sources", [])
    if not isinstance(stale, list) or any(not isinstance(x, str) for x in stale):
        errors.append("stale_sources must be an array of source IDs")
        stale = []
    if stale:
        errors.append("stale source snapshots: " + ", ".join(sorted(stale)))
    if errors:
        return {"schema_version": SCHEMA_VERSION, "status": "inconclusive", "errors": sorted(errors), "waves": [], "items": []}

    plan_items = []
    for wave_index, wave in enumerate(waves, 1):
        for item_id in wave:
            item = indexed[item_id]
            plan_items.append({
                "id": item_id,
                "wave": wave_index,
                "owner": item["owner"],
                "depends_on": sorted(item.get("depends_on", [])),
                "state": item["state"],
                "rationale": item.get("rationale", "Eligible after all declared prerequisites are satisfied."),
                "source_refs": sorted(item.get("source_refs", [])) if isinstance(item.get("source_refs", []), list) else [],
                "parallel_with": [other for other in wave if other != item_id],
            })
    return {
        "schema_version": SCHEMA_VERSION,
        "status": "planned" if plan_items else "no_eligible_work",
        "source_revisions": {k: source_revisions[k] for k in sorted(source_revisions)},
        "waves": waves,
        "items": plan_items,
        "execution_authorized": False,
        "dispatched": False,
        "limitations": ["Plan only: no scheduling, authorization, dispatch, mutation, merge, deployment, or completion is performed."],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("snapshot", type=Path)
    args = parser.parse_args()
    try:
        snapshot = json.loads(args.snapshot.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        print(json.dumps({"status": "invalid", "errors": [str(exc)]}), file=sys.stderr)
        return 2
    result = evaluate(snapshot)
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0 if result["status"] in {"planned", "no_eligible_work"} else 1


if __name__ == "__main__":
    raise SystemExit(main())
