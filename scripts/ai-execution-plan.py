#!/usr/bin/env python3
"""Build a deterministic, non-executing AI harness/runner compatibility plan.

This module never starts a process, calls a provider, acquires a lease, or
changes a repository. Only explicitly verified 'supported' records can be
reported as eligible for a separately authorized execution adapter.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

STATUSES = {"supported", "documented-only", "pending", "unsupported", "unavailable", "stale"}


def read_json(path: Path) -> dict[str, Any]:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"cannot read {path}: {exc}") from exc
    if not isinstance(value, dict):
        raise ValueError(f"{path} must contain a JSON object")
    return value


def _index(rows: Any, label: str) -> dict[str, dict[str, Any]]:
    if not isinstance(rows, list):
        raise ValueError(f"{label} must be an array")
    result: dict[str, dict[str, Any]] = {}
    for row in rows:
        if not isinstance(row, dict) or not isinstance(row.get("id"), str) or not row["id"]:
            raise ValueError(f"every {label} entry must have a non-empty id")
        if row["id"] in result:
            raise ValueError(f"duplicate {label} id: {row['id']}")
        if row.get("status") not in STATUSES and label != "agent profiles":
            raise ValueError(f"invalid status for {label} {row['id']}: {row.get('status')}")
        result[row["id"]] = row
    return result


def _strings(value: Any, field: str, owner: str) -> set[str]:
    if not isinstance(value, list) or any(not isinstance(item, str) or not item for item in value):
        raise ValueError(f"{owner}.{field} must be an array of non-empty strings")
    return set(value)


def plan_execution(
    agents_doc: dict[str, Any],
    harnesses_doc: dict[str, Any],
    backends_doc: dict[str, Any],
    runners_doc: dict[str, Any],
    task_doc: dict[str, Any],
) -> dict[str, Any]:
    docs = (agents_doc, harnesses_doc, backends_doc, runners_doc, task_doc)
    if any(doc.get("schema_version") != 1 for doc in docs):
        raise ValueError("all inputs must use schema_version 1")

    agents = _index(agents_doc.get("profiles"), "agent profiles")
    harnesses = _index(harnesses_doc.get("harnesses"), "harnesses")
    backends = _index(backends_doc.get("backends"), "runner backends")
    runners = _index(runners_doc.get("profiles"), "runner profiles")
    task = task_doc.get("task")
    if not isinstance(task, dict):
        raise ValueError("task must be an object")

    agent_id = task.get("agent_profile_id")
    if agent_id not in agents:
        raise ValueError(f"unknown agent profile: {agent_id}")
    required = _strings(task.get("required_capabilities", []), "required_capabilities", "task")
    requested_harnesses = _strings(task.get("requested_harness_ids", []), "requested_harness_ids", "task")
    requested_runners = _strings(task.get("requested_runner_profile_ids", []), "requested_runner_profile_ids", "task")

    unknown_harnesses = requested_harnesses - set(harnesses)
    unknown_runners = requested_runners - set(runners)
    if unknown_harnesses or unknown_runners:
        raise ValueError(f"unknown requested harnesses={sorted(unknown_harnesses)} runners={sorted(unknown_runners)}")

    candidates = []
    for runner_id, runner in sorted(runners.items()):
        if runner.get("agent_profile_id") != agent_id:
            continue
        if requested_runners and runner_id not in requested_runners:
            continue
        runner_harnesses = _strings(runner.get("harness_ids", []), "harness_ids", f"runner {runner_id}")
        if requested_harnesses and not (runner_harnesses & requested_harnesses):
            continue
        backend_id = runner.get("backend_id")
        if backend_id not in backends:
            raise ValueError(f"runner {runner_id} references unknown backend {backend_id}")
        backend = backends[backend_id]
        runner_caps = _strings(runner.get("capabilities", []), "capabilities", f"runner {runner_id}")
        backend_caps = _strings(backend.get("capabilities", []), "capabilities", f"backend {backend_id}")
        harness_ids = sorted(runner_harnesses & requested_harnesses) if requested_harnesses else sorted(runner_harnesses)
        if not harness_ids:
            candidates.append({
                "runner_profile_id": runner_id, "backend_id": backend_id, "harness_id": None,
                "eligible": False, "reason_codes": ["no_verified_harness_binding"],
            })
            continue
        for harness_id in harness_ids:
            harness = harnesses[harness_id]
            harness_caps = _strings(harness.get("capabilities", []), "capabilities", f"harness {harness_id}")
            reasons = []
            for label, record in (("runner", runner), ("backend", backend), ("harness", harness)):
                if record.get("status") != "supported":
                    reasons.append(f"{label}_{record.get('status', 'unknown')}")
            missing = sorted(required - (runner_caps & backend_caps & harness_caps))
            if missing:
                reasons.append("missing_capabilities:" + ",".join(missing))
            candidates.append({
                "runner_profile_id": runner_id,
                "backend_id": backend_id,
                "harness_id": harness_id,
                "execution_mode": backend.get("execution_mode", "unknown"),
                "eligible": not reasons,
                "reason_codes": reasons,
                "negotiated_capabilities": sorted(required - set(missing)),
            })

    candidates.sort(key=lambda row: (row["runner_profile_id"], row.get("harness_id") or ""))
    eligible = [row for row in candidates if row["eligible"]]
    return {
        "schema_version": 1,
        "plan_only": True,
        "execution_performed": False,
        "agent_profile_id": agent_id,
        "required_capabilities": sorted(required),
        "candidate_count": len(candidates),
        "eligible_count": len(eligible),
        "status": "ready-for-separate-authorization" if eligible else "blocked-no-verified-execution-path",
        "candidates": candidates,
        "safety_note": "A plan is not authorization. No runner lease, provider call, process, workflow, or repository mutation was performed.",
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--agents", type=Path, required=True)
    parser.add_argument("--harnesses", type=Path, required=True)
    parser.add_argument("--backends", type=Path, required=True)
    parser.add_argument("--runners", type=Path, required=True)
    parser.add_argument("--task", type=Path, required=True)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    try:
        result = plan_execution(*(read_json(path) for path in (
            args.agents, args.harnesses, args.backends, args.runners, args.task
        )))
    except ValueError as exc:
        print(f"ai-execution-plan: {exc}", file=sys.stderr)
        return 1
    rendered = json.dumps(result, indent=2, sort_keys=True) + "\n"
    if args.output:
        args.output.write_text(rendered, encoding="utf-8")
    else:
        sys.stdout.write(rendered)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
