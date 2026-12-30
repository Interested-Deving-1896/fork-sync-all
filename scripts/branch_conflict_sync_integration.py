"""Validate the read-only handoff between branch sync and conflict evidence."""
from __future__ import annotations

from typing import Any


def assess_handoff(sync_plan: Any, conflict_report: Any) -> dict[str, Any]:
    """Qualify two reports for joint human review; never authorize execution."""
    reasons: list[str] = []
    if not isinstance(sync_plan, dict):
        reasons.append("branch synchronization plan is missing or malformed")
    if not isinstance(conflict_report, dict):
        reasons.append("conflict evidence report is missing or malformed")
    if reasons:
        return _blocked(reasons)

    if sync_plan.get("status") != "conflict_review" or sync_plan.get("operation") != "manual_review":
        reasons.append("branch synchronization plan is not a diverged manual-review case")
    if sync_plan.get("execution") != "not_authorized_read_only_plan":
        reasons.append("branch synchronization plan is not explicitly read-only")
    if conflict_report.get("status") != "review_required":
        reasons.append("conflict evidence is incomplete or does not contain reviewable conflicts")
    if conflict_report.get("complete") is not True:
        reasons.append("conflict inventory is not complete")
    if conflict_report.get("read_only") is not True or conflict_report.get("execution") != "none":
        reasons.append("conflict report is not explicitly read-only")
    if conflict_report.get("resolution_applied") is not False:
        reasons.append("conflict report does not prove that no resolution was applied")

    expected = {
        "repository": sync_plan.get("base_repo"),
        "base_ref": sync_plan.get("base_ref"),
        "head_ref": sync_plan.get("head_ref"),
        "base_sha": sync_plan.get("expected_base_sha"),
        "head_sha": sync_plan.get("expected_head_sha"),
    }
    for field, value in expected.items():
        if not isinstance(value, str) or not value:
            reasons.append(f"branch synchronization plan is missing {field}")
        elif conflict_report.get(field) != value:
            reasons.append(f"conflict evidence {field} does not match the pinned branch plan")

    if reasons:
        return _blocked(reasons)
    return {
        "schema_version": 1,
        "status": "human_review_ready",
        "repository": expected["repository"],
        "base_ref": expected["base_ref"],
        "head_ref": expected["head_ref"],
        "base_sha": expected["base_sha"],
        "head_sha": expected["head_sha"],
        "conflict_count": conflict_report.get("conflict_count"),
        "human_review_required": True,
        "read_only": True,
        "execution": "none",
        "resolution_applied": False,
        "branch_update": False,
        "merge": False,
        "rebase": False,
        "force_push": False,
        "mirror_propagation": False,
        "reasons": [],
    }


def _blocked(reasons: list[str]) -> dict[str, Any]:
    return {
        "schema_version": 1,
        "status": "blocked",
        "human_review_required": True,
        "read_only": True,
        "execution": "none",
        "resolution_applied": False,
        "branch_update": False,
        "merge": False,
        "rebase": False,
        "force_push": False,
        "mirror_propagation": False,
        "reasons": sorted(set(reasons)),
    }
