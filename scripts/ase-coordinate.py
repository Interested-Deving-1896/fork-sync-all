#!/usr/bin/env python3
"""Aggregate pinned, read-only engine plans without executing their proposals.

Inputs are JSON envelopes with an engine_id and a plan produced by an
existing FSA planner. This coordinator does not invoke providers, mutate
repositories, or authorize execution.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
from typing import Any


ALLOWED_MODES = {"observe", "compare", "plan", "verify"}


class CoordinationError(ValueError):
    """Raised when an engine plan cannot be safely coordinated."""


def validate_record(record: Any) -> tuple[str, dict[str, Any]]:
    if not isinstance(record, dict):
        raise CoordinationError("plan record must be an object")
    engine_id = record.get("engine_id")
    plan = record.get("plan")
    if not isinstance(engine_id, str) or not engine_id.strip():
        raise CoordinationError("engine_id must be a non-empty string")
    if not isinstance(plan, dict):
        raise CoordinationError(f"{engine_id}: plan must be an object")

    required = {
        "schema_version", "request_id", "mode", "source_revision",
        "target_revision", "complete", "execution_enabled",
        "classifications", "proposed_operations", "blockers", "summary",
    }
    missing = sorted(required - plan.keys())
    if missing:
        raise CoordinationError(
            f"{engine_id}: missing plan fields: " + ", ".join(missing)
        )
    if plan["schema_version"] != 1:
        raise CoordinationError(f"{engine_id}: unsupported plan schema_version")
    if not isinstance(plan["request_id"], str) or not plan["request_id"]:
        raise CoordinationError(f"{engine_id}: request_id must be non-empty")
    if not isinstance(plan["mode"], str) or plan["mode"] not in ALLOWED_MODES:
        raise CoordinationError(f"{engine_id}: unsupported or unsafe mode")
    for key in ("source_revision", "target_revision"):
        if not isinstance(plan[key], str) or not plan[key]:
            raise CoordinationError(f"{engine_id}: {key} must be non-empty")
    if not isinstance(plan["complete"], bool):
        raise CoordinationError(f"{engine_id}: complete must be boolean")
    if plan["execution_enabled"] is not False:
        raise CoordinationError(f"{engine_id}: executable plans are rejected")
    for key in ("classifications", "proposed_operations", "blockers"):
        if not isinstance(plan[key], list):
            raise CoordinationError(f"{engine_id}: {key} must be an array")
    if not isinstance(plan["summary"], dict):
        raise CoordinationError(f"{engine_id}: summary must be an object")
    if any(not isinstance(item, dict) for item in plan["classifications"]):
        raise CoordinationError(f"{engine_id}: classifications must contain objects")
    if any(not isinstance(item, dict) for item in plan["proposed_operations"]):
        raise CoordinationError(f"{engine_id}: proposed_operations must contain objects")
    if any(not isinstance(item, dict) for item in plan["blockers"]):
        raise CoordinationError(f"{engine_id}: blockers must contain objects")
    for collection in ("classifications", "proposed_operations", "blockers"):
        if any("engine_id" in item for item in plan[collection]):
            raise CoordinationError(f"{engine_id}: {collection} cannot override engine provenance")
    if (not plan["complete"] or plan["mode"] != "plan") and plan["proposed_operations"]:
        raise CoordinationError(f"{engine_id}: proposals require a complete plan-mode result")
    return engine_id, plan


def coordinate(coordination_id: str, records: list[Any]) -> dict[str, Any]:
    if not isinstance(coordination_id, str) or not coordination_id.strip():
        raise CoordinationError("coordination_id must be a non-empty string")
    if not records:
        raise CoordinationError("at least one engine plan is required")

    accepted: list[tuple[str, dict[str, Any]]] = []
    seen: set[str] = set()
    for record in records:
        engine_id, plan = validate_record(record)
        if engine_id in seen:
            raise CoordinationError(f"duplicate engine_id: {engine_id}")
        seen.add(engine_id)
        accepted.append((engine_id, plan))

    accepted.sort(key=lambda item: item[0])
    classifications: list[dict[str, Any]] = []
    proposals: list[dict[str, Any]] = []
    blockers: list[dict[str, Any]] = []
    engine_summaries: list[dict[str, Any]] = []

    for engine_id, plan in accepted:
        engine_summaries.append({
            "engine_id": engine_id,
            "request_id": plan["request_id"],
            "mode": plan["mode"],
            "source_revision": plan["source_revision"],
            "target_revision": plan["target_revision"],
            "complete": plan["complete"],
            "classifications": len(plan["classifications"]),
            "proposals": len(plan["proposed_operations"]),
            "blockers": len(plan["blockers"]),
        })
        classifications.extend(
            {"engine_id": engine_id, **item} for item in plan["classifications"]
        )
        proposals.extend(
            {"engine_id": engine_id, **item} for item in plan["proposed_operations"]
        )
        blockers.extend(
            {"engine_id": engine_id, **item} for item in plan["blockers"]
        )

    classifications.sort(key=lambda item: (item["engine_id"], str(item.get("object_id", ""))))
    proposals.sort(key=lambda item: (item["engine_id"], str(item.get("object_id", ""))))
    blockers.sort(key=lambda item: (item["engine_id"], str(item.get("object_id", ""))))

    return {
        "schema_version": 1,
        "coordination_id": coordination_id,
        "execution_enabled": False,
        "engine_plans": engine_summaries,
        "classifications": classifications,
        "proposed_operations": proposals,
        "blockers": blockers,
        "summary": {
            "engines": len(engine_summaries),
            "classifications": len(classifications),
            "proposals": len(proposals),
            "blockers": len(blockers),
            "incomplete_engines": sum(not item["complete"] for item in engine_summaries),
        },
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--coordination-id", required=True)
    parser.add_argument("--plan", action="append", required=True,
                        help="JSON envelope file; repeat once per engine")
    args = parser.parse_args(argv)
    try:
        records = [
            json.loads(Path(path).read_text(encoding="utf-8"))
            for path in args.plan
        ]
        result = coordinate(args.coordination_id, records)
    except (OSError, json.JSONDecodeError, CoordinationError) as exc:
        print(json.dumps({"error": str(exc)}, sort_keys=True))
        return 2
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
