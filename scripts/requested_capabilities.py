#!/usr/bin/env python3
"""Reconcile supplied requests against the canonical registry without owning either."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

SCHEMA_VERSION = 1
VALID_KINDS = {"capability", "engine", "integration", "adapter", "workflow", "test", "documentation"}


def evaluate(snapshot: Any) -> dict[str, Any]:
    errors: list[str] = []
    if not isinstance(snapshot, dict):
        return {"schema_version": SCHEMA_VERSION, "status": "invalid", "errors": ["snapshot must be an object"], "requests": []}
    if snapshot.get("schema_version") != SCHEMA_VERSION:
        errors.append("schema_version must be integer 1")
    requests = snapshot.get("requests")
    registry = snapshot.get("registry_entries")
    if not isinstance(requests, list):
        errors.append("requests must be an array")
        requests = []
    if not isinstance(registry, list):
        errors.append("registry_entries must be an array copied from the canonical registry snapshot")
        registry = []
    if errors:
        return {"schema_version": SCHEMA_VERSION, "status": "invalid", "errors": errors, "requests": []}

    index: dict[tuple[str, str], dict[str, Any]] = {}
    for i, entry in enumerate(registry):
        if not isinstance(entry, dict):
            errors.append(f"registry_entries[{i}] must be an object")
            continue
        kind, entry_id = entry.get("kind"), entry.get("id")
        if not isinstance(kind, str) or kind not in {"engine", "capability"} or not isinstance(entry_id, str) or not entry_id.strip():
            errors.append(f"registry_entries[{i}] requires kind engine/capability and non-empty string id")
            continue
        lifecycle = entry.get("lifecycle", "unknown")
        if not isinstance(lifecycle, str) or not lifecycle.strip():
            errors.append(f"registry entry {kind}:{entry_id} has an invalid lifecycle value")
            continue
        for field in ("owner", "source_ref"):
            value = entry.get(field)
            if value is not None and (not isinstance(value, str) or not value.strip()):
                errors.append(f"registry entry {kind}:{entry_id} has an invalid {field}")
        key = (kind, entry_id)
        if key in index:
            errors.append(f"duplicate canonical registry entry: {kind}:{entry_id}")
        else:
            index[key] = entry
    if errors:
        return {"schema_version": SCHEMA_VERSION, "status": "invalid", "errors": sorted(errors), "requests": []}

    output = []
    seen: set[str] = set()
    for i, request in enumerate(requests):
        if not isinstance(request, dict):
            errors.append(f"requests[{i}] must be an object")
            continue
        request_id = request.get("request_id")
        kind = request.get("requested_kind")
        target_id = request.get("target_id")
        if not isinstance(request_id, str) or not request_id.strip():
            errors.append(f"requests[{i}].request_id is required")
            continue
        if request_id in seen:
            errors.append(f"duplicate request_id: {request_id}")
            continue
        seen.add(request_id)
        if not isinstance(kind, str) or kind not in VALID_KINDS:
            errors.append(f"request {request_id} has invalid requested_kind")
            continue
        if not isinstance(request.get("original_text"), str) or not request["original_text"].strip():
            errors.append(f"request {request_id} must preserve original_text")
            continue
        if not isinstance(request.get("source_ref"), str) or not request["source_ref"].strip():
            errors.append(f"request {request_id} must include source_ref")
            continue
        if not isinstance(target_id, str) or not target_id.strip():
            errors.append(f"request {request_id} must include an explicit target_id")
            continue
        requested_at = request.get("requested_at")
        if requested_at is not None and not isinstance(requested_at, str):
            errors.append(f"request {request_id} has an invalid requested_at value")
            continue

        registry_kind = kind if kind in {"engine", "capability"} else None
        record = index.get((registry_kind, target_id)) if registry_kind else None
        if registry_kind is None:
            coverage = "not_applicable"
            lifecycle = "not_registry_managed"
            owner = None
            entry_ref = None
        elif record is None:
            coverage = "missing"
            lifecycle = "unknown"
            owner = None
            entry_ref = None
        else:
            lifecycle = record.get("lifecycle", "unknown")
            owner = record.get("owner")
            entry_ref = record.get("source_ref")
            if lifecycle == "operational":
                coverage = "available"
            elif lifecycle in {"partial", "planned", "blocked"}:
                coverage = "partial" if lifecycle == "partial" else "not_yet_available"
            elif lifecycle == "deprecated":
                coverage = "deprecated"
            else:
                coverage = "unverified"
        output.append({
            "request_id": request_id,
            "original_text": request["original_text"],
            "source_ref": request["source_ref"],
            "requested_at": requested_at,
            "requested_kind": kind,
            "target_id": target_id,
            "coverage": coverage,
            "registry_lifecycle": lifecycle,
            "registry_owner": owner,
            "registry_source_ref": entry_ref,
            "assessment": (
                "registry_not_applicable" if registry_kind is None
                else "exact_id_match" if record
                else "no_exact_registry_match"
            ),
            "provenance": "canonical_registry_snapshot" if record else "request_snapshot_only",
            "implementation_verified": False,
            "workflow_binding_verified": False,
        })
    if errors:
        return {"schema_version": SCHEMA_VERSION, "status": "invalid", "errors": sorted(errors), "requests": []}
    return {
        "schema_version": SCHEMA_VERSION,
        "status": "assessed",
        "requests": sorted(output, key=lambda x: x["request_id"]),
        "summary": {
            state: sum(1 for item in output if item["coverage"] == state)
            for state in ("available", "partial", "not_yet_available", "missing", "deprecated", "unverified", "not_applicable")
        },
        "limitations": [
            "Exact identifier matching only; no fuzzy inference or silent request rewriting.",
            "An operational registry lifecycle is reported as registry state, not independent proof of implementation or workflow execution.",
            "This evaluator does not accept/reject requests, authorize work, create backlog records, or trigger implementation.",
        ],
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
    return 0 if result["status"] == "assessed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
