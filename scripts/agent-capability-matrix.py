#!/usr/bin/env python3
"""Build an evidence-first agent × engine matrix from explicit inventories."""
from __future__ import annotations
import argparse
import json
import sys
from pathlib import Path
from typing import Any

STATUSES = {"pending","not-applicable","unsupported","documented-only","tested","passed","failed","stale"}

def read_json(path: Path) -> dict[str, Any]:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"cannot read {path}: {exc}") from exc
    if not isinstance(value, dict):
        raise ValueError(f"{path} must contain a JSON object")
    return value

def build_matrix(profiles: dict[str, Any], engines: dict[str, Any], evaluations: dict[str, Any]) -> dict[str, Any]:
    if any(item.get("schema_version") != 1 for item in (profiles, engines, evaluations)):
        raise ValueError("all inputs must use schema_version 1")
    agents, engine_rows, results = profiles.get("profiles"), engines.get("engines"), evaluations.get("evaluations", [])
    if not isinstance(agents, list) or not isinstance(engine_rows, list) or not isinstance(results, list):
        raise ValueError("profiles, engines, and evaluations must be arrays")
    agent_ids = [item.get("id") for item in agents if isinstance(item, dict)]
    engine_ids = [item.get("id") for item in engine_rows if isinstance(item, dict)]
    if len(agent_ids) != len(agents) or len(set(agent_ids)) != len(agent_ids):
        raise ValueError("every profile must have a unique id")
    if len(engine_ids) != len(engine_rows) or len(set(engine_ids)) != len(engine_ids):
        raise ValueError("every engine must have a unique id")
    indexed = {}
    for result in results:
        if not isinstance(result, dict):
            raise ValueError("each evaluation must be an object")
        key, status = (result.get("profile_id"), result.get("engine_id")), result.get("status")
        if key in indexed:
            raise ValueError(f"duplicate evaluation: {key[0]} × {key[1]}")
        if key[0] not in agent_ids or key[1] not in engine_ids:
            raise ValueError(f"evaluation references unknown profile or engine: {key}")
        if status not in STATUSES:
            raise ValueError(f"invalid evaluation status: {status}")
        if status in {"tested","passed","failed","stale"} and not result.get("evidence"):
            raise ValueError(f"{status} evaluation requires an evidence reference")
        indexed[key] = result
    rows = []
    for engine in engine_rows:
        for profile in agents:
            result = indexed.get((profile["id"], engine["id"]))
            rows.append({
                "profile_id": profile["id"], "profile_kind": profile.get("kind", "unknown"),
                "profile_label": profile.get("label", profile["id"]),
                "engine_id": engine["id"], "engine_label": engine.get("label", engine["id"]),
                "status": result["status"] if result else "pending",
                "evidence": result.get("evidence") if result else None,
                "last_tested": result.get("last_tested") if result else None,
                "notes": result.get("notes", "") if result else "No evaluation recorded; suitability is unknown."
            })
    return {"schema_version":1,"engine_count":len(engine_rows),"profile_count":len(agents),
            "evaluation_count":len(indexed),"rows":rows}

def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profiles", type=Path, required=True)
    parser.add_argument("--engines", type=Path, required=True)
    parser.add_argument("--evaluations", type=Path, required=True)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    try:
        result = build_matrix(read_json(args.profiles), read_json(args.engines), read_json(args.evaluations))
    except ValueError as exc:
        print(f"agent-capability-matrix: {exc}", file=sys.stderr)
        return 1
    rendered = json.dumps(result, indent=2, sort_keys=True) + "\n"
    if args.output: args.output.write_text(rendered, encoding="utf-8")
    else: sys.stdout.write(rendered)
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
