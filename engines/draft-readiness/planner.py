#!/usr/bin/env python3
"""Offline, fail-closed evaluator for pull/merge-request lifecycle readiness."""

from __future__ import annotations

DRAFT_PREFIXES = ("draft:", "wip:", "[draft]")


def _is_draft(request: dict) -> bool:
    title = str(request.get("title", "")).strip().casefold()
    return request.get("draft") is True or any(title.startswith(p) for p in DRAFT_PREFIXES)


def _count_pair(request: dict, field: str) -> tuple[int, int] | None:
    value = request.get(field)
    if not isinstance(value, dict):
        return None
    required, completed = value.get("required"), value.get("completed")
    if (not isinstance(required, int) or isinstance(required, bool)
            or not isinstance(completed, int) or isinstance(completed, bool)
            or required < 0 or completed < 0 or completed > required):
        return None
    return required, completed


def evaluate(request: dict, policy: dict) -> dict:
    """Return a recommendation; never perform a provider-side action."""
    if not isinstance(request, dict) or not isinstance(policy, dict):
        raise ValueError("request and policy must be objects")
    if policy.get("schema_version") != 1:
        raise ValueError("unsupported policy schema_version")
    if policy.get("enabled") is not False or policy.get("mode") != "dry_run":
        raise ValueError("only disabled dry_run policy is accepted")
    if policy.get("allow_provider_mutations") is not False:
        raise ValueError("provider mutations must remain disabled")

    blockers: list[str] = []
    unknown: list[str] = []
    evidence: dict = {}

    if _is_draft(request):
        return _result("KEEP_DRAFT", ["draft_state_or_title_marker"], [], evidence)

    if request.get("author_declared_ready") is not True:
        return _result("KEEP_DRAFT", ["author_readiness_not_declared"], [], evidence)

    head = request.get("source_head_sha")
    pipeline = request.get("pipeline")
    if not isinstance(head, str) or not head:
        unknown.append("source_head_sha_missing")
    elif not isinstance(pipeline, dict):
        unknown.append("pipeline_evidence_missing")
    else:
        pipeline_sha = pipeline.get("sha")
        pipeline_status = pipeline.get("status")
        evidence["pipeline"] = {"sha": pipeline_sha, "status": pipeline_status}
        if not pipeline_sha or not pipeline_status:
            unknown.append("pipeline_evidence_incomplete")
        elif pipeline_sha != head:
            blockers.append("pipeline_not_for_current_head")
        elif pipeline_status.casefold() in {"failed", "canceled", "cancelled", "skipped"}:
            blockers.append("head_pipeline_not_successful")
        elif pipeline_status.casefold() != "success":
            unknown.append("head_pipeline_not_complete")

    conflicts = request.get("has_conflicts")
    if conflicts is True:
        blockers.append("merge_conflicts")
    elif conflicts is not False:
        unknown.append("conflict_state_unknown")

    discussions = request.get("blocking_discussions_resolved")
    if discussions is False:
        blockers.append("blocking_discussions_unresolved")
    elif discussions is not True:
        unknown.append("blocking_discussion_state_unknown")

    for field, label in (("acceptance_criteria", "acceptance_criteria"),
                         ("required_reviews", "required_reviews")):
        pair = _count_pair(request, field)
        if pair is None:
            unknown.append(f"{label}_evidence_missing_or_invalid")
        elif pair[1] < pair[0]:
            if field == "acceptance_criteria":
                blockers.append("acceptance_criteria_incomplete")
            else:
                unknown.append("required_reviews_incomplete")
        evidence[field] = {"required": pair[0], "completed": pair[1]} if pair else None

    approvals = request.get("approvals")
    if not isinstance(approvals, dict):
        unknown.append("approval_evidence_missing")
    else:
        required, received = approvals.get("required"), approvals.get("received")
        if not all(isinstance(v, int) and not isinstance(v, bool) and v >= 0
                   for v in (required, received)):
            unknown.append("approval_evidence_invalid")
        elif received < required:
            unknown.append("approvals_incomplete")
        evidence["approvals"] = {"required": required, "received": received}

    for field in ("security_gate", "policy_gate"):
        state = request.get(field)
        if state == "failed":
            blockers.append(f"{field}_failed")
        elif state != "passed":
            unknown.append(f"{field}_not_verified")

    if blockers:
        return _result("BLOCKED", blockers, unknown, evidence)
    if unknown:
        return _result("NEEDS_HUMAN_DECISION", [], unknown, evidence)

    # A readiness recommendation is not an authorization token.
    if request.get("merge_authorized") is True:
        return _result("READY_TO_MERGE", [], [], evidence)
    return _result("READY_FOR_REVIEW", [], [], evidence)


def _result(disposition: str, blockers: list[str], unknown: list[str], evidence: dict) -> dict:
    return {
        "schema_version": 1,
        "disposition": disposition,
        "blockers": blockers,
        "unknowns": unknown,
        "evidence": evidence,
        "provider_action": "none",
        "merge_authorized": False,
        "executed": False,
        "human_review_required": True,
    }
