#!/usr/bin/env python3
"""Deterministic, offline PR/MR status assessment; never authorizes mutations."""
from __future__ import annotations

import json
import re
import sys
from datetime import datetime

CHECKS = {"passed", "failed", "pending", "queued", "skipped", "neutral", "cancelled", "timed_out", "stale", "incomplete", "unavailable", "unknown"}
REVIEWS = {"none_requested", "requested", "pending", "approved", "changes_requested", "dismissed", "stale", "unknown"}
REVIEW_REQUIREMENTS = {"required", "not_required", "unknown"}
LIFECYCLES = {"draft", "ready_for_review", "closed", "merged", "unknown"}
MERGEABILITY = {"mergeable", "conflicting", "blocked_by_policy", "blocked_by_required_review", "blocked_by_checks", "blocked_by_draft", "blocked_by_branch_update", "unavailable", "unknown"}
POLICY = {"satisfied", "blocked", "unknown", "not_applicable"}
SHA = re.compile(r"^[0-9a-fA-F]{40,64}$")


def require_string(value: object, field: str) -> None:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(field + " must be a non-empty string")


def reconcile(snapshot: dict) -> dict:
    """Assess supplied evidence. A positive assessment is not merge authorization."""
    if not isinstance(snapshot, dict):
        raise ValueError("snapshot must be an object")
    required = ("schema_version", "repository_id", "request_id", "head_sha", "base_sha", "checks", "review", "review_requirement", "lifecycle", "mergeability", "policy", "evidence")
    missing = [key for key in required if key not in snapshot]
    if missing:
        raise ValueError("missing required fields: " + ", ".join(missing))
    if snapshot["schema_version"] != "1.0.0":
        raise ValueError("unsupported schema_version")
    require_string(snapshot["repository_id"], "repository_id")
    require_string(snapshot["request_id"], "request_id")

    for key, allowed in (("checks", CHECKS), ("review", REVIEWS), ("review_requirement", REVIEW_REQUIREMENTS),
                         ("lifecycle", LIFECYCLES), ("mergeability", MERGEABILITY)):
        if not isinstance(snapshot[key], str) or snapshot[key] not in allowed:
            raise ValueError("invalid " + key + " state")
    if snapshot["review_requirement"] == "not_required":
        require_string(snapshot.get("review_requirement_source"), "review_requirement_source")
    elif "review_requirement_source" in snapshot:
        require_string(snapshot["review_requirement_source"], "review_requirement_source")
    for key in ("head_sha", "base_sha"):
        if not isinstance(snapshot[key], str) or not SHA.fullmatch(snapshot[key]):
            raise ValueError("invalid " + key)

    policy, evidence = snapshot["policy"], snapshot["evidence"]
    if not isinstance(policy, dict) or not isinstance(policy.get("state"), str) or policy["state"] not in POLICY:
        raise ValueError("invalid policy state")
    if not isinstance(evidence, dict) or not isinstance(evidence.get("complete"), bool) or not isinstance(evidence.get("fresh"), bool):
        raise ValueError("invalid evidence completeness/freshness")
    observed_at = evidence.get("observed_at")
    require_string(observed_at, "evidence.observed_at")
    try:
        parsed_observed_at = datetime.fromisoformat(observed_at.replace("Z", "+00:00"))
        if parsed_observed_at.tzinfo is None or parsed_observed_at.utcoffset() is None:
            raise ValueError("timezone offset required")
    except ValueError as exc:
        raise ValueError("evidence.observed_at must be timezone-aware ISO-8601") from exc
    for key in ("head_sha", "base_sha"):
        if not isinstance(evidence.get(key), str) or not SHA.fullmatch(evidence[key]):
            raise ValueError("invalid evidence." + key)
    sources = evidence.get("sources")
    if not isinstance(sources, list) or not sources or any(not isinstance(item, str) or not item.strip() for item in sources):
        raise ValueError("evidence.sources must contain at least one non-empty string")

    revision_match = evidence["head_sha"].lower() == snapshot["head_sha"].lower() and evidence["base_sha"].lower() == snapshot["base_sha"].lower()
    evidence_valid = evidence["complete"] and evidence["fresh"] and revision_match
    reasons = []
    if not evidence["complete"]:
        reasons.append("evidence_incomplete")
    if not evidence["fresh"]:
        reasons.append("evidence_stale")
    if not revision_match:
        reasons.append("revision_mismatch")

    lifecycle = snapshot["lifecycle"]
    review = snapshot["review"]
    review_requirement = snapshot["review_requirement"]
    checks = snapshot["checks"]
    policy_state = policy["state"]
    mergeability = snapshot["mergeability"]

    if lifecycle == "draft":
        disposition = "draft"
        reasons.append("draft_cannot_be_merged")
    elif lifecycle == "closed":
        disposition = "closed"
    elif lifecycle == "merged":
        disposition = "merged_verified" if evidence_valid else "merged_unverified"
    elif lifecycle == "unknown":
        disposition = "unknown"
        reasons.append("lifecycle_unknown")
    elif not evidence_valid:
        disposition = "partial"
    elif checks != "passed":
        disposition = "checks_pending" if checks in {"pending", "queued"} else "checks_blocked"
        reasons.append("checks_not_passed")
    elif review_requirement == "unknown":
        disposition = "review_policy_unknown"
        reasons.append("review_requirement_not_proven")
    elif review_requirement == "required" and review != "approved":
        disposition = "awaiting_review" if review in {"none_requested", "requested", "pending"} else "review_blocked"
        reasons.append("required_review_not_satisfied")
    elif policy_state == "blocked":
        disposition = "policy_blocked"
        reasons.append("policy_blocked")
    elif policy_state != "satisfied":
        disposition = "policy_unknown"
        reasons.append("policy_not_proven_satisfied")
    elif mergeability != "mergeable":
        disposition = "mergeability_unknown" if mergeability in {"unknown", "unavailable"} else "merge_blocked"
        reasons.append("mergeability_not_confirmed")
    else:
        disposition = "eligibility_candidate"

    explanation_parts = []
    if checks == "passed":
        explanation_parts.append(f"Checks passed for head SHA {snapshot['head_sha']}; this is a check-only result.")
    else:
        explanation_parts.append(f"Checks are {checks}; they have not been established as passed.")
    if lifecycle == "draft":
        explanation_parts.append("This request is still a draft and cannot be merged.")
    elif lifecycle == "closed":
        explanation_parts.append("This request is closed.")
    elif lifecycle == "merged":
        explanation_parts.append("This request is already merged; evidence verification is reported separately.")
    if review == "none_requested":
        explanation_parts.append("No reviewers have been requested; that is not evidence of approval.")
    elif review == "approved":
        explanation_parts.append("An approval is recorded in the supplied review evidence.")
    elif review_requirement == "required":
        explanation_parts.append(f"Review policy requires approval; observed review state is {review}.")
    elif review_requirement == "unknown":
        explanation_parts.append("Whether review is required is unknown because authoritative policy evidence is missing.")
    elif review_requirement == "not_required":
        explanation_parts.append("Review is reported as not required only because an explicit policy source was supplied.")
    if not evidence_valid:
        explanation_parts.append("Evidence is incomplete, stale, or not bound to the exact head and base revisions.")
    if policy_state != "satisfied":
        explanation_parts.append(f"Policy state is {policy_state}; it is not proven satisfied.")
    if mergeability != "mergeable":
        explanation_parts.append(f"Mergeability is {mergeability}; mergeability is not confirmed.")

    next_actions = []
    if lifecycle == "draft":
        next_actions.append({"action": "A human may decide whether to mark the request ready for review.", "owner": "#962 lifecycle owner", "non_authorizing": True})
    if review_requirement == "required" and review != "approved":
        next_actions.append({"action": "Have the required review requested and completed through the repository's normal review process.", "owner": "Human operator / repository review policy", "non_authorizing": True})
    if review_requirement == "unknown":
        next_actions.append({"action": "Establish the authoritative review requirement and its provenance.", "owner": "#1631 readiness owner", "non_authorizing": True})
    if not evidence_valid:
        next_actions.append({"action": "Refresh and reconcile evidence against the exact head and base SHAs.", "owner": "#1156 check-evidence owner", "non_authorizing": True})
    if policy_state != "satisfied":
        next_actions.append({"action": "Resolve missing or blocking protection and policy evidence.", "owner": "#1631 readiness owner / #1542 merge-eligibility owner", "non_authorizing": True})
    if mergeability != "mergeable":
        next_actions.append({"action": "Reconcile conflicts, branch-update requirements, and mergeability evidence.", "owner": "#1631 readiness owner", "non_authorizing": True})
    if disposition == "eligibility_candidate":
        next_actions.append({"action": "Submit this non-authorizing candidate to the existing guarded merge-eligibility and authorization process; do not treat it as permission to merge.", "owner": "#1542 and #1011", "non_authorizing": True})

    return {
        "repository_id": snapshot["repository_id"],
        "request_id": snapshot["request_id"],
        "head_sha": snapshot["head_sha"],
        "base_sha": snapshot["base_sha"],
        "dimensions": {
            "checks": checks,
            "review": review,
            "review_requirement": review_requirement,
            "lifecycle": lifecycle,
            "mergeability": mergeability,
            "policy": policy_state,
            "evidence": "fresh_complete" if evidence_valid else "incomplete_or_stale"
        },
        "overall_disposition": disposition,
        "explanation": " ".join(explanation_parts),
        "next_actions": next_actions,
        "reasons": sorted(set(reasons)),
        "checks_passed_is_check_only": checks == "passed",
        "eligibility_candidate_is_not_authorization": True,
        "merge_authorized": False,
        "mutations_performed": False
    }


def main() -> int:
    try:
        data = json.load(sys.stdin)
        print(json.dumps(reconcile(data), sort_keys=True, separators=(",", ":")))
        return 0
    except (ValueError, TypeError, KeyError, json.JSONDecodeError) as exc:
        print(json.dumps({"error": str(exc)}, sort_keys=True), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
