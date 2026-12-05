#!/usr/bin/env python3
"""Build a deterministic, offline-only parallel execution and runner handoff plan.

This planner consumes declared runner-pool observations. It never contacts a
forge, allocates a runner, dispatches work, transfers credentials, or executes
a task. Runner inventory/capacity remains owned by FSA's Runner Manager (#1163).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path
from typing import Any

TRUST = {"untrusted": 0, "standard": 1, "privileged": 2}
DIGEST = re.compile(r"^[a-f0-9]{64}$")


class PlanError(ValueError):
    """The requested plan is invalid or cannot be placed safely."""


def _identifier(value: Any, field: str) -> str:
    if not isinstance(value, str) or not value.strip() or len(value) > 128:
        raise PlanError(f"{field} must be a non-empty string of at most 128 characters")
    return value.strip()


def _unique_objects(items: Any, field: str, id_key: str) -> dict[str, dict[str, Any]]:
    if not isinstance(items, list):
        raise PlanError(f"{field} must be an array")
    result: dict[str, dict[str, Any]] = {}
    for item in items:
        if not isinstance(item, dict):
            raise PlanError(f"{field} entries must be objects")
        identity = _identifier(item.get(id_key), f"{field}.{id_key}")
        if identity in result:
            raise PlanError(f"duplicate {field} identity: {identity}")
        result[identity] = item
    return result


def _trust(value: Any, field: str) -> int:
    if value not in TRUST:
        raise PlanError(f"{field} must be one of {', '.join(TRUST)}")
    return TRUST[value]


def build_plan(document: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(document, dict) or document.get("schema_version") != "1.0":
        raise PlanError("schema_version must be '1.0'")
    operation_id = _identifier(document.get("operation_id"), "operation_id")
    max_parallelism = document.get("max_parallelism")
    if isinstance(max_parallelism, bool) or not isinstance(max_parallelism, int) or not 1 <= max_parallelism <= 64:
        raise PlanError("max_parallelism must be an integer from 1 to 64")

    tasks = _unique_objects(document.get("tasks"), "tasks", "task_id")
    pools = _unique_objects(document.get("runner_pools"), "runner_pools", "pool_id")
    if not tasks:
        raise PlanError("tasks must contain at least one task")
    if not pools:
        raise PlanError("runner_pools must contain at least one declared pool")

    normalized_pools: dict[str, dict[str, Any]] = {}
    for pool_id, pool in pools.items():
        profile_id = _identifier(pool.get("profile_id"), f"runner_pools[{pool_id}].profile_id")
        slots = pool.get("available_slots")
        if isinstance(slots, bool) or not isinstance(slots, int) or slots < 0:
            raise PlanError(f"runner pool {pool_id} available_slots must be a non-negative integer")
        capabilities = pool.get("capabilities", [])
        if not isinstance(capabilities, list) or any(not isinstance(x, str) for x in capabilities):
            raise PlanError(f"runner pool {pool_id} capabilities must be strings")
        normalized_pools[pool_id] = {
            "profile_id": profile_id,
            "available_slots": slots,
            "capabilities": set(capabilities),
            "trust": _trust(pool.get("trust_level", "standard"), f"runner pool {pool_id} trust_level"),
        }

    dependencies: dict[str, set[str]] = {}
    requirements: dict[str, dict[str, Any]] = {}
    for task_id, task in tasks.items():
        deps = task.get("depends_on", [])
        if not isinstance(deps, list) or any(not isinstance(x, str) for x in deps):
            raise PlanError(f"task {task_id} depends_on must be an array of task IDs")
        if task_id in deps or len(deps) != len(set(deps)):
            raise PlanError(f"task {task_id} has a self-dependency or duplicate dependency")
        unknown = set(deps) - set(tasks)
        if unknown:
            raise PlanError(f"task {task_id} references unknown dependencies: {sorted(unknown)}")
        required = task.get("required_capabilities", [])
        if not isinstance(required, list) or any(not isinstance(x, str) for x in required):
            raise PlanError(f"task {task_id} required_capabilities must be strings")
        requirements[task_id] = {
            "capabilities": set(required),
            "trust": _trust(task.get("minimum_trust", "untrusted"), f"task {task_id} minimum_trust"),
            "profile_id": task.get("runner_profile"),
        }
        if requirements[task_id]["profile_id"] is not None:
            requirements[task_id]["profile_id"] = _identifier(
                requirements[task_id]["profile_id"], f"task {task_id} runner_profile"
            )
        dependencies[task_id] = set(deps)

    remaining = set(tasks)
    completed: set[str] = set()
    waves: list[list[dict[str, str]]] = []
    while remaining:
        ready = sorted(task_id for task_id in remaining if dependencies[task_id] <= completed)
        if not ready:
            raise PlanError(f"dependency graph contains a cycle among: {sorted(remaining)}")
        wave: list[dict[str, str]] = []
        wave_slots = {pool_id: pool["available_slots"] for pool_id, pool in normalized_pools.items()}
        for task_id in ready:
            if len(wave) >= max_parallelism:
                break
            req = requirements[task_id]
            eligible = []
            for pool_id, pool in normalized_pools.items():
                if wave_slots[pool_id] <= 0:
                    continue
                if req["profile_id"] and req["profile_id"] != pool["profile_id"]:
                    continue
                if not req["capabilities"] <= pool["capabilities"] or pool["trust"] < req["trust"]:
                    continue
                eligible.append(pool_id)
            if not eligible:
                raise PlanError(f"no declared runner pool can safely place task {task_id}")
            pool_id = sorted(eligible)[0]
            wave_slots[pool_id] -= 1
            wave.append({"task_id": task_id, "pool_id": pool_id,
                         "runner_profile": normalized_pools[pool_id]["profile_id"]})
        if not wave:
            raise PlanError("planner could not make progress")
        waves.append(wave)
        completed.update(item["task_id"] for item in wave)
        remaining.difference_update(completed)

    placements = {item["task_id"]: item for wave in waves for item in wave}
    handoffs = document.get("handoffs", [])
    if not isinstance(handoffs, list):
        raise PlanError("handoffs must be an array")
    normalized_handoffs = []
    for index, handoff in enumerate(handoffs):
        if not isinstance(handoff, dict):
            raise PlanError("handoff entries must be objects")
        source = _identifier(handoff.get("source_task"), f"handoffs[{index}].source_task")
        target = _identifier(handoff.get("target_task"), f"handoffs[{index}].target_task")
        if source not in placements or target not in placements or source == target:
            raise PlanError(f"handoff {index} references invalid source/target tasks")
        if source not in dependencies[target]:
            raise PlanError(f"handoff {index} target must explicitly depend on its source task")
        digest = handoff.get("artifact_sha256")
        if not isinstance(digest, str) or not DIGEST.fullmatch(digest):
            raise PlanError(f"handoff {index} requires a lowercase SHA-256 artifact digest")
        artifact_ref = _identifier(handoff.get("artifact_ref"), f"handoffs[{index}].artifact_ref")
        normalized_handoffs.append({
            "source_task": source, "target_task": target,
            "source_pool_id": placements[source]["pool_id"],
            "target_pool_id": placements[target]["pool_id"],
            "artifact_ref": artifact_ref, "artifact_sha256": digest,
            "credential_transfer": False,
        })

    canonical = json.dumps({"operation_id": operation_id, "waves": waves,
                            "handoffs": normalized_handoffs}, sort_keys=True, separators=(",", ":"))
    return {
        "schema_version": "1.0",
        "operation_id": operation_id,
        "plan_id": "fsa-parallel-" + hashlib.sha256(canonical.encode()).hexdigest()[:20],
        "plan_only": True,
        "dispatch_enabled": False,
        "runner_allocation_enabled": False,
        "credential_transfer": False,
        "max_parallelism": max_parallelism,
        "waves": waves,
        "handoffs": normalized_handoffs,
        "limitations": [
            "Runner pools are declared observations; this plan does not reserve or allocate capacity.",
            "Execution, dispatch, runner-to-runner transfer and credential handling are not performed.",
            "Revalidate runner inventory, authorization and evidence before any separately authorized execution.",
        ],
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", required=True, type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args(argv)
    try:
        document = json.loads(args.input.read_text(encoding="utf-8"))
        result = build_plan(document)
        payload = json.dumps(result, indent=2, sort_keys=True) + "\n"
        if args.output:
            args.output.write_text(payload, encoding="utf-8")
        else:
            sys.stdout.write(payload)
    except (OSError, json.JSONDecodeError, PlanError) as exc:
        print(f"parallel-execution-plan: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
