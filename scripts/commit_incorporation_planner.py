#!/usr/bin/env python3
"""Deterministic, read-only planner for commit incorporation and consolidation."""
from __future__ import annotations

import json
import sys
from typing import Any, Mapping

VERSION = "1.0.0"
DIRECTIONS = {"branch_stack", "repositories_to_monorepo", "monorepo_to_repositories"}
TERMINAL = {"duplicate", "blocked", "conflict"}

def _validate(payload: Mapping[str, Any]) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    target, changes = payload.get("target"), payload.get("changes")
    if not isinstance(target, dict):
        raise ValueError("target must be an object")
    for field in ("repository", "ref", "expected_sha", "observed_sha", "direction"):
        if not isinstance(target.get(field), str) or not target[field].strip():
            raise ValueError(f"target.{field} must be a non-empty string")
    if target["direction"] not in DIRECTIONS:
        raise ValueError("target.direction is unsupported")
    if not isinstance(changes, list) or any(not isinstance(x, dict) for x in changes):
        raise ValueError("changes must be an array of objects")
    ids: set[str] = set()
    for item in changes:
        for field in ("change_id", "source_repository", "source_ref", "commit_sha", "patch_id"):
            if not isinstance(item.get(field), str) or not item[field].strip():
                raise ValueError(f"each change requires non-empty {field}")
        if item["change_id"] in ids:
            raise ValueError("change_id values must be unique")
        ids.add(item["change_id"])
        if not isinstance(item.get("paths"), list) or any(not isinstance(x, str) or not x.strip() for x in item["paths"]):
            raise ValueError(f"{item['change_id']}.paths must be an array of non-empty strings")
        dependencies = item.get("dependencies", [])
        if not isinstance(dependencies, list) or any(not isinstance(dep, str) or not dep.strip() for dep in dependencies):
            raise ValueError(f"{item['change_id']}.dependencies must be an array of non-empty change IDs")
        if len(dependencies) != len(set(dependencies)):
            raise ValueError(f"{item['change_id']}.dependencies must not contain duplicates")
    return dict(target), list(changes)

def _depends_on(change_id: str, other_id: str, by_id: dict[str, dict[str, Any]], seen: set[str] | None = None) -> bool:
    seen = seen or set()
    if change_id in seen:
        return False
    seen.add(change_id)
    for dependency in by_id[change_id].get("dependencies", []):
        if dependency == other_id or (dependency in by_id and _depends_on(dependency, other_id, by_id, seen)):
            return True
    return False

def plan(payload: Mapping[str, Any]) -> dict[str, Any]:
    target, changes = _validate(payload)
    by_id = {item["change_id"]: item for item in changes}
    target_patch_ids = payload.get("target_patch_ids", [])
    if not isinstance(target_patch_ids, list) or any(not isinstance(x, str) or not x.strip() for x in target_patch_ids):
        raise ValueError("target_patch_ids must be an array of non-empty strings")
    existing = set(target_patch_ids)

    results: dict[str, dict[str, Any]] = {}
    if target["expected_sha"] != target["observed_sha"]:
        for item in changes:
            results[item["change_id"]] = {
                "change_id": item["change_id"], "status": "blocked",
                "reason": "stale_target_ref", "evidence": [target["expected_sha"], target["observed_sha"]],
            }
    else:
        first_by_patch: dict[str, str] = {}
        for item in sorted(changes, key=lambda x: x["change_id"]):
            cid, patch_id = item["change_id"], item["patch_id"]
            if item.get("verified") is not True:
                results[cid] = {"change_id": cid, "status": "blocked", "reason": "source_change_not_verified"}
            elif patch_id in existing:
                results[cid] = {"change_id": cid, "status": "already_incorporated", "reason": "patch_id_present_on_target"}
            elif patch_id in first_by_patch:
                results[cid] = {"change_id": cid, "status": "duplicate", "reason": "patch_equivalent_change", "duplicate_of": first_by_patch[patch_id]}
            else:
                first_by_patch[patch_id] = cid
                results[cid] = {"change_id": cid, "status": "candidate", "reason": "awaiting_dependency_and_conflict_checks"}

        for cid, item in by_id.items():
            if results[cid]["status"] != "candidate":
                continue
            if item.get("verified") is not True:
                results[cid] = {"change_id": cid, "status": "blocked", "reason": "source_change_not_verified"}
                continue
            missing = sorted(set(item.get("dependencies", [])) - set(by_id))
            if missing:
                results[cid] = {"change_id": cid, "status": "blocked", "reason": "unknown_dependencies", "dependencies": missing}
                continue
            failed = sorted(dep for dep in item.get("dependencies", [])
                            if results.get(dep, {}).get("status") in TERMINAL)
            if failed:
                results[cid] = {"change_id": cid, "status": "blocked", "reason": "dependency_not_incorporable", "dependencies": failed}

        # Propagate blocked/duplicate dependencies before sorting. A change already
        # present on the target satisfies a dependency; a duplicate or blocked
        # source does not establish the dependency's identity or postcondition.
        changed = True
        while changed:
            changed = False
            for cid, item in by_id.items():
                if results[cid]["status"] != "candidate":
                    continue
                failed = sorted(dep for dep in item.get("dependencies", [])
                                if results.get(dep, {}).get("status") in TERMINAL)
                if failed:
                    results[cid] = {"change_id": cid, "status": "blocked",
                                    "reason": "dependency_not_incorporable", "dependencies": failed}
                    changed = True

        # Kahn topological sort; deterministic tie-breaking by change ID.
        indegree = {cid: 0 for cid in by_id if results[cid]["status"] == "candidate"}
        outgoing = {cid: [] for cid in indegree}
        for cid in indegree:
            for dep in by_id[cid].get("dependencies", []):
                if dep in indegree:
                    indegree[cid] += 1
                    outgoing[dep].append(cid)
        ready = sorted(cid for cid, degree in indegree.items() if degree == 0)
        ordered: list[str] = []
        while ready:
            cid = ready.pop(0)
            ordered.append(cid)
            for child in sorted(outgoing[cid]):
                indegree[child] -= 1
                if indegree[child] == 0:
                    ready.append(child)
                    ready.sort()
        for cid, degree in indegree.items():
            if degree > 0:
                results[cid] = {"change_id": cid, "status": "blocked", "reason": "dependency_cycle"}

        # Independent changes touching the same path are conservatively held.
        active = [cid for cid in ordered if results[cid]["status"] == "candidate"]
        for index, left in enumerate(active):
            for right in active[index + 1:]:
                if set(by_id[left]["paths"]) & set(by_id[right]["paths"]):
                    if not _depends_on(left, right, by_id) and not _depends_on(right, left, by_id):
                        overlap = sorted(set(by_id[left]["paths"]) & set(by_id[right]["paths"]))
                        results[left] = {"change_id": left, "status": "conflict", "reason": "independent_path_overlap", "with": right, "paths": overlap}
                        results[right] = {"change_id": right, "status": "conflict", "reason": "independent_path_overlap", "with": left, "paths": overlap}

        for cid in ordered:
            if results[cid]["status"] == "candidate":
                results[cid] = {"change_id": cid, "status": "ready", "reason": "verified_and_ordered"}

    ordered_ready = [cid for cid in sorted(by_id) if results[cid]["status"] == "ready"]
    # Preserve dependency order in the ready list.
    if target["expected_sha"] == target["observed_sha"]:
        ordered_ready = [cid for cid in locals().get("ordered", []) if results[cid]["status"] == "ready"]
    counts = {status: sum(x["status"] == status for x in results.values())
              for status in ("ready", "already_incorporated", "duplicate", "conflict", "blocked")}
    return {
        "schema_version": "1.0",
        "planner_version": VERSION,
        "read_only": True,
        "mutation_performed": False,
        "target": target,
        "summary": {"total": len(changes), **counts},
        "proposed_order": ordered_ready,
        "changes": [results[cid] for cid in sorted(results)],
        "limitations": [
            "Patch-ID equivalence is supplied by the trusted inventory producer; this planner does not run Git.",
            "Path overlap is a conservative conflict signal, not a textual merge analysis.",
            "The plan must be revalidated against exact refs immediately before any separately authorized write.",
        ],
    }

def main() -> int:
    try:
        payload = json.load(sys.stdin)
        print(json.dumps(plan(payload), indent=2, sort_keys=True))
    except (json.JSONDecodeError, ValueError, TypeError):
        print('{"error":"incorporation plan rejected","read_only":true}', file=sys.stderr)
        return 2
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
