#!/usr/bin/env python3
"""Offline, deterministic planner for FSA umbrella change-set finalization.

This module has no provider clients and performs no repository or issue writes.
It consumes a complete normalized snapshot and emits a reviewable plan only.
"""
from __future__ import annotations

import hashlib
import re
import json
from typing import Any

SCHEMA_VERSION = "1.0"
CHANGE_KINDS = {"pull_request", "merge_request", "commit"}
ALL_KINDS = CHANGE_KINDS | {"issue"}
RELATION_KINDS = {
    "contains_commit",
    "closes_issue",
    "depends_on",
    "equivalent_to",
    "references_change",
    "conflicts_with",
}


class PlanInputError(ValueError):
    """Raised when the supplied snapshot is malformed or unsafe to plan."""


def _canonical(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def _require_object(value: Any, name: str) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise PlanInputError(f"{name}_must_be_object")
    return value


def _identity(record: dict[str, Any]) -> tuple[str, str, str]:
    ident = _require_object(record.get("identity"), "record_identity")
    provider, repository, native_id = (ident.get(k) for k in ("provider", "repository", "id"))
    if not all(isinstance(v, str) and v.strip() for v in (provider, repository, native_id)):
        raise PlanInputError("record_identity_incomplete")
    return provider, repository, native_id


def _readiness(record: dict[str, Any], target: dict[str, Any]) -> tuple[list[str], list[str]]:
    blockers: list[str] = []
    unknowns: list[str] = []
    kind = record["kind"]
    if kind in {"pull_request", "merge_request"}:
        if record.get("state") not in {"open", "merged"}:
            blockers.append(f"{record['id']}:not_open_or_merged")
        if record.get("mergeable") is not True:
            (blockers if record.get("mergeable") is False else unknowns).append(
                f"{record['id']}:mergeability_not_verified"
            )
        checks = record.get("required_checks")
        if checks != "success":
            (blockers if checks in {"failure", "cancelled", "timed_out"} else unknowns).append(
                f"{record['id']}:required_checks_{checks or 'missing_or_unknown'}"
            )
        if record.get("approval_required") is True and record.get("approved") is not True:
            (blockers if record.get("approved") is False else unknowns).append(
                f"{record['id']}:required_approval_missing_or_unknown"
            )
        for field in ("base_ref", "head_ref"):
            value = record.get(field)
            if not isinstance(value, str) or not value.strip():
                unknowns.append(f"{record['id']}:missing_{field}")
        if isinstance(record.get("base_ref"), str) and record["base_ref"] != target["ref"]:
            blockers.append(f"{record['id']}:incompatible_target_ref")
        for field in ("base_sha", "head_sha"):
            value = record.get(field)
            if not isinstance(value, str) or re.fullmatch(r"[0-9a-fA-F]{40}|[0-9a-fA-F]{64}", value) is None:
                unknowns.append(f"{record['id']}:missing_or_invalid_{field}")
        if isinstance(record.get("base_sha"), str) and record["base_sha"] != target["base_sha"]:
            blockers.append(f"{record['id']}:stale_base_sha")
    elif kind == "commit":
        source_ref = record.get("source_ref")
        if not isinstance(source_ref, str) or not source_ref.strip():
            unknowns.append(f"{record['id']}:missing_source_ref")
        value = record.get("sha")
        if not isinstance(value, str) or re.fullmatch(r"[0-9a-fA-F]{40}|[0-9a-fA-F]{64}", value) is None:
            unknowns.append(f"{record['id']}:missing_or_invalid_sha")
    return blockers, unknowns


def build_plan(snapshot: dict[str, Any]) -> dict[str, Any]:
    """Build a stable plan from normalized data; never performs provider I/O."""
    root = _require_object(snapshot, "snapshot")
    if root.get("schema_version") != SCHEMA_VERSION:
        raise PlanInputError("unsupported_schema_version")
    operation_id = root.get("operation_id")
    if not isinstance(operation_id, str) or not operation_id.strip():
        raise PlanInputError("operation_id_required")

    target = _require_object(root.get("target"), "target")
    for field in ("provider", "repository", "ref", "base_sha"):
        if not isinstance(target.get(field), str) or not target[field].strip():
            raise PlanInputError(f"target_{field}_required")
    if re.fullmatch(r"[0-9a-fA-F]{40}|[0-9a-fA-F]{64}", target["base_sha"]) is None:
        raise PlanInputError("target_base_sha_invalid")

    inventory = _require_object(root.get("inventory"), "inventory")
    if inventory.get("complete") is not True or inventory.get("pagination_complete") is not True:
        raise PlanInputError("inventory_incomplete")
    records = inventory.get("records")
    if not isinstance(records, list):
        raise PlanInputError("records_must_be_array")

    by_id: dict[str, dict[str, Any]] = {}
    identities: set[tuple[str, str, str]] = set()
    for raw in records:
        record = _require_object(raw, "record")
        rid, kind = record.get("id"), record.get("kind")
        if not isinstance(rid, str) or not rid.strip() or rid in by_id:
            raise PlanInputError("record_id_missing_or_duplicate")
        if kind not in ALL_KINDS:
            raise PlanInputError(f"{rid}:unsupported_record_kind")
        identity = _identity(record)
        if identity in identities:
            raise PlanInputError("duplicate_provider_identity")
        identities.add(identity)
        by_id[rid] = record

    requested = root.get("requested_change_ids")
    if not isinstance(requested, list) or not requested or any(
        not isinstance(x, str) or x not in by_id or by_id[x]["kind"] not in CHANGE_KINDS
        for x in requested
    ):
        raise PlanInputError("requested_change_ids_invalid")

    relationships = root.get("relationships", [])
    if not isinstance(relationships, list):
        raise PlanInputError("relationships_must_be_array")
    adjacency: dict[str, set[str]] = {rid: set() for rid in by_id}
    verified_edges: list[dict[str, Any]] = []
    dependency_graph: dict[str, set[str]] = {rid: set() for rid in by_id}
    for edge in relationships:
        edge = _require_object(edge, "relationship")
        source, dest, kind = edge.get("from_id"), edge.get("to_id"), edge.get("type")
        if source not in by_id or dest not in by_id or kind not in RELATION_KINDS:
            raise PlanInputError("relationship_endpoint_or_type_invalid")
        if edge.get("verified") is not True or not isinstance(edge.get("evidence_ref"), str) or not edge["evidence_ref"].strip():
            continue
        verified_edges.append({
            "from_id": source, "to_id": dest, "type": kind,
            "evidence_ref": edge["evidence_ref"], "verified": True,
        })
        if kind in {"contains_commit", "equivalent_to", "references_change"}:
            adjacency[source].add(dest)
            adjacency[dest].add(source)
        if kind == "depends_on":
            # Direction is dependent -> prerequisite; selecting a dependent
            # pulls prerequisites, never unrelated downstream dependents.
            adjacency[source].add(dest)
            dependency_graph[source].add(dest)
        elif kind == "closes_issue":
            # An issue is attached to its referenced change, not used to pull
            # unrelated change records into the umbrella set.
            adjacency[source].add(dest)

    selected: set[str] = set()
    pending = list(sorted(set(requested)))
    while pending:
        current = pending.pop()
        if current in selected:
            continue
        selected.add(current)
        pending.extend(sorted(adjacency[current] - selected))

    # Include issue records only when an explicit verified closes_issue edge
    # points from a selected change to that issue.
    for edge in verified_edges:
        if edge["type"] == "closes_issue" and edge["from_id"] in selected:
            selected.add(edge["to_id"])

    selected_records = [by_id[rid] for rid in sorted(selected)]
    blockers: list[str] = []
    dependency_order: list[str] = []
    visiting: set[str] = set()
    visited: set[str] = set()

    def visit_dependency(node: str) -> None:
        if node in visiting:
            blockers.append("dependency_cycle")
            return
        if node in visited:
            return
        visiting.add(node)
        for dependency in sorted(dependency_graph[node] & selected):
            visit_dependency(dependency)
        visiting.remove(node)
        visited.add(node)
        dependency_order.append(node)

    for node in sorted(selected):
        visit_dependency(node)
    unknowns: list[str] = []
    for record in selected_records:
        b, u = _readiness(record, target)
        blockers.extend(b)
        unknowns.extend(u)
    for edge in verified_edges:
        if edge["type"] == "conflicts_with" and edge["from_id"] in selected and edge["to_id"] in selected:
            blockers.append(f"conflict:{edge['from_id']}:{edge['to_id']}")

    target_evidence = root.get("target_incorporation")
    verified_incorporation = False
    if isinstance(target_evidence, dict):
        included_ids = target_evidence.get("included_change_ids")
        result_sha = target_evidence.get("target_sha")
        verified_incorporation = (
            target_evidence.get("verified") is True
            and target_evidence.get("target_provider") == target["provider"]
            and target_evidence.get("target_repository") == target["repository"]
            and target_evidence.get("target_ref") == target["ref"]
            and target_evidence.get("target_base_sha") == target["base_sha"]
            and isinstance(result_sha, str)
            and re.fullmatch(r"[0-9a-fA-F]{40}|[0-9a-fA-F]{64}", result_sha) is not None
            and isinstance(included_ids, list)
            and all(isinstance(item, str) for item in included_ids)
            and set(included_ids) == {
                r["id"] for r in selected_records if r["kind"] in CHANGE_KINDS
            }
            and isinstance(target_evidence.get("evidence_ref"), str)
            and bool(target_evidence.get("evidence_ref").strip())
        )

    issue_proposals = []
    for record in selected_records:
        if record["kind"] != "issue":
            continue
        criteria = record.get("completion_criteria")
        if verified_incorporation and isinstance(criteria, list) and criteria and all(
            isinstance(item, str) and item.strip() for item in criteria
        ):
            issue_proposals.append({
                "issue_id": record["id"],
                "action": "propose_close_after_separate_authorization",
                "completion_criteria": criteria,
                "target_evidence_ref": target_evidence["evidence_ref"],
            })
        else:
            issue_proposals.append({
                "issue_id": record["id"],
                "action": "keep_open",
                "reason": "completion_criteria_or_verified_target_incorporation_missing",
            })

    status = "blocked" if blockers else ("insufficient_evidence" if unknowns else "plan_only")
    plan = {
        "schema_version": SCHEMA_VERSION,
        "operation_id": operation_id,
        "mode": "offline_read_only_plan",
        "target": target,
        "requested_change_ids": sorted(set(requested)),
        "dependency_order": dependency_order,
        "selected_records": [
            {"id": r["id"], "kind": r["kind"], "identity": r["identity"]}
            for r in selected_records
        ],
        "relationships": sorted(verified_edges, key=lambda x: (x["from_id"], x["to_id"], x["type"], x["evidence_ref"])),
        "excluded_record_ids": sorted(set(by_id) - selected),
        "blockers": sorted(set(blockers)),
        "unknowns": sorted(set(unknowns)),
        "target_incorporation_verified": verified_incorporation,
        "issue_reconciliation": sorted(issue_proposals, key=lambda x: x["issue_id"]),
        "status": status,
        "writes_performed": False,
    }
    plan["plan_digest"] = hashlib.sha256(_canonical(plan).encode("utf-8")).hexdigest()
    return plan


def main() -> int:
    import sys
    try:
        snapshot = json.load(sys.stdin)
        print(_canonical(build_plan(snapshot)))
        return 0
    except (json.JSONDecodeError, PlanInputError) as exc:
        print(_canonical({"status": "invalid_input", "error": str(exc), "writes_performed": False}))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
