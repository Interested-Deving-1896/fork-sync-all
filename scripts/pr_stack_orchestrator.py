#!/usr/bin/env python3
"""Offline, provider-neutral PR/MR stack planner. It plans; it never executes."""
from __future__ import annotations
import hashlib
import json
import re
import sys
from collections import defaultdict
from typing import Any

VERSION = "0.2.0"
REQUIRED_IDENTITY = ("id", "provider", "repository", "source_branch", "target_branch", "head_sha", "base_sha")


class PlanError(ValueError):
    pass


def _canonical(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def _sha256(value: Any) -> str:
    return hashlib.sha256(_canonical(value).encode("utf-8")).hexdigest()


def _valid_git_sha(value: Any) -> bool:
    return isinstance(value, str) and re.fullmatch(r"[0-9a-fA-F]{40,64}", value) is not None


def _status(value: Any) -> str:
    if isinstance(value, dict):
        return str(value.get("status", "unknown")).lower()
    return str(value).lower() if value is not None else "unknown"


def _validate_inventory(payload: dict[str, Any]) -> tuple[dict[str, dict[str, Any]], list[str]]:
    if payload.get("schema_version") != "1":
        raise PlanError("schema_version must be '1'")
    target = payload.get("target")
    if not isinstance(target, dict):
        raise PlanError("target must be an object")
    for key in ("provider", "repository", "branch", "base_sha"):
        if not isinstance(target.get(key), str) or not target[key].strip():
            raise PlanError(f"target.{key} is required")
    if not _valid_git_sha(target["base_sha"]):
        raise PlanError("target.base_sha must be a 40-64 character hexadecimal Git object ID")
    if not isinstance(payload.get("inventory_complete"), bool):
        raise PlanError("inventory_complete must be a boolean")
    requests = payload.get("change_requests")
    if not isinstance(requests, list) or not requests:
        raise PlanError("change_requests must be a non-empty array")
    by_id: dict[str, dict[str, Any]] = {}
    errors: list[str] = []
    for index, item in enumerate(requests):
        if not isinstance(item, dict):
            raise PlanError(f"change_requests[{index}] must be an object")
        for key in REQUIRED_IDENTITY:
            if not isinstance(item.get(key), str) or not item[key].strip():
                raise PlanError(f"change_requests[{index}].{key} is required")
        ident = item["id"]
        for sha_field in ("head_sha", "base_sha"):
            if not _valid_git_sha(item[sha_field]):
                raise PlanError(f"{ident}.{sha_field} must be a 40-64 character hexadecimal Git object ID")
        if ident in by_id:
            raise PlanError(f"duplicate change request id: {ident}")
        if not isinstance(item.get("dependencies"), list):
            raise PlanError(f"{ident}.dependencies must be an array")
        by_id[ident] = item
    for ident, item in by_id.items():
        if item["provider"] != target["provider"]:
            errors.append(f"{ident}:target_provider_mismatch")
        if item["repository"] != target["repository"]:
            errors.append(f"{ident}:target_repository_mismatch")
        if item["target_branch"] != target["branch"]:
            errors.append(f"{ident}:target_branch_mismatch")
        if item["base_sha"] != target["base_sha"]:
            errors.append(f"{ident}:base_sha_mismatch")
        for dep in item["dependencies"]:
            if not isinstance(dep, dict) or not isinstance(dep.get("id"), str):
                errors.append(f"{ident}:malformed_dependency")
                continue
            if dep["id"] not in by_id:
                errors.append(f"{ident}:missing_dependency:{dep['id']}")
            if dep.get("kind") not in ("explicit", "inferred"):
                errors.append(f"{ident}:dependency_kind_unknown:{dep['id']}")
            if dep.get("kind") == "inferred" and (dep.get("reviewed") is not True or not dep.get("evidence")):
                errors.append(f"{ident}:unreviewed_inferred_dependency:{dep['id']}")
    return by_id, errors


def _readiness(item: dict[str, Any], inventory_complete: bool) -> tuple[str, list[str]]:
    blockers: list[str] = []
    if not inventory_complete:
        blockers.append("inventory_incomplete")
    if item.get("discovery_complete") is not True:
        blockers.append("discovery_incomplete")
    if item.get("topology_complete") is not True:
        blockers.append("topology_incomplete")
    for field in ("checks", "reviews", "codeowners", "branch_protection"):
        status = _status(item.get(field))
        if status != "success":
            blockers.append(f"{field}:{status}")
    if item.get("mergeable") is not True:
        blockers.append(f"mergeable:{_status(item.get('mergeable'))}")
    if item.get("provider_merge_supported") is not True:
        blockers.append(f"provider_merge_supported:{_status(item.get('provider_merge_supported'))}")
    if item.get("conflict") is True:
        blockers.append("conflict")
    return ("ready" if not blockers else "blocked"), sorted(set(blockers))


def _topological_order(by_id: dict[str, dict[str, Any]]) -> tuple[list[str], bool]:
    incoming = {ident: set() for ident in by_id}
    outgoing: dict[str, set[str]] = defaultdict(set)
    for ident, item in by_id.items():
        for dep in item["dependencies"]:
            dep_id = dep.get("id") if isinstance(dep, dict) else None
            if dep_id in by_id:
                incoming[ident].add(dep_id)
                outgoing[dep_id].add(ident)
    ready = sorted(ident for ident, deps in incoming.items() if not deps)
    order: list[str] = []
    while ready:
        current = ready.pop(0)
        order.append(current)
        for child in sorted(outgoing[current]):
            incoming[child].discard(current)
            if not incoming[child] and child not in order and child not in ready:
                ready.append(child)
        ready.sort()
    has_cycle = len(order) != len(by_id)
    if has_cycle:
        # Retain every item in the blocked report; never silently omit cycle members.
        order = sorted(by_id)
    return order, has_cycle


def build_plan(payload: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(payload, dict):
        raise PlanError("input must be an object")
    by_id, inventory_errors = _validate_inventory(payload)
    target = payload["target"]
    inventory_complete = payload["inventory_complete"] is True
    order, cycle = _topological_order(by_id)
    global_blockers = list(inventory_errors)
    if not inventory_complete:
        global_blockers.append("inventory_incomplete")
    if cycle:
        global_blockers.append("dependency_cycle")
    readiness = {ident: _readiness(item, inventory_complete) for ident, item in by_id.items()}
    sequential = []
    prior_blocked = False
    for ident in order:
        item = by_id[ident]
        state, blockers = readiness[ident]
        if prior_blocked:
            blockers = sorted(set(blockers + ["upstream_stack_item_blocked"]))
            state = "blocked"
        if global_blockers:
            blockers = sorted(set(blockers + global_blockers))
            state = "blocked"
        sequential.append({
            "id": ident, "provider": item["provider"], "repository": item["repository"],
            "source_branch": item["source_branch"], "target_branch": item["target_branch"],
            "head_sha": item["head_sha"], "base_sha": item["base_sha"],
            "depends_on": sorted(dep["id"] for dep in item["dependencies"] if isinstance(dep, dict) and dep.get("id") in by_id),
            "status": "merge_recommended" if state == "ready" else "blocked",
            "blockers": blockers, "revalidation_required_before_each_merge": True,
            "independent_postflight_required_after_each_merge": True,
            "authorization": "fresh_operation_bound_1011_required", "writer": "1240",
        })
        if state != "ready":
            prior_blocked = True
    umbrella_blockers = list(global_blockers)
    for ident, (_, blockers) in readiness.items():
        umbrella_blockers.extend(f"{ident}:{blocker}" for blocker in blockers)
    umbrella_ready = not umbrella_blockers and len(order) == len(by_id)
    umbrella = {
        "status": "candidate_ready_for_draft_review" if umbrella_ready else "blocked",
        "target": target,
        "included_change_requests": [{
            "id": ident, "provider": by_id[ident]["provider"], "repository": by_id[ident]["repository"],
            "source_branch": by_id[ident]["source_branch"], "head_sha": by_id[ident]["head_sha"],
            "base_sha": by_id[ident]["base_sha"],
            "depends_on": sorted(dep["id"] for dep in by_id[ident]["dependencies"] if isinstance(dep, dict) and dep.get("id") in by_id),
        } for ident in order],
        "blockers": sorted(set(umbrella_blockers)), "draft_only": True,
        "component_requests_remain_open_unchanged": True, "combined_head_checks_required": True,
        "merge_authorization": "separate_fresh_operation_bound_1011_required",
    }
    core = {
        "schema_version": "1", "planner_version": VERSION, "read_only": True,
        "execution_performed": False, "target": target,
        "sequential_component_plan": sequential, "umbrella_integration_plan": umbrella,
    }
    return {**core, "plan_sha256": _sha256(core)}


def main() -> int:
    try:
        print(json.dumps(build_plan(json.load(sys.stdin)), indent=2, sort_keys=True))
        return 0
    except (json.JSONDecodeError, PlanError, TypeError) as exc:
        print(json.dumps({"error": str(exc), "read_only": True}), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
