#!/usr/bin/env python3
"""Deterministic, offline PR/MR status truthfulness reconciler."""
from __future__ import annotations
import json
import sys

CHECK_BLOCKERS = {"failed", "pending", "queued", "skipped", "neutral", "cancelled", "timed_out", "stale", "incomplete", "unavailable", "unknown"}
VALID_CHECKS = {"passed", *CHECK_BLOCKERS}
VALID_REVIEWS = {"none_requested", "requested", "pending", "approved", "changes_requested", "dismissed", "stale", "unknown"}
VALID_LIFECYCLE = {"draft", "ready_for_review", "closed", "merged", "unknown"}
VALID_MERGEABILITY = {"mergeable", "conflicting", "blocked_by_policy", "blocked_by_required_review", "blocked_by_checks", "blocked_by_draft", "blocked_by_branch_update", "unavailable", "unknown"}

def reconcile(snapshot: dict) -> dict:
    if not isinstance(snapshot, dict):
        raise ValueError("snapshot must be an object")
    required = ("schema_version", "repository_id", "request_id", "head_sha", "base_sha", "checks", "review", "lifecycle", "mergeability", "policy", "evidence")
    missing = [key for key in required if key not in snapshot]
    if missing:
        raise ValueError("missing required fields: " + ", ".join(missing))
    if snapshot["schema_version"] != "1.0.0":
        raise ValueError("unsupported schema_version")
    for key, allowed in (("checks", VALID_CHECKS), ("review", VALID_REVIEWS), ("lifecycle", VALID_LIFECYCLE), ("mergeability", VALID_MERGEABILITY)):
        if snapshot[key] not in allowed:
            raise ValueError("invalid " + key + " state")
    policy, evidence = snapshot["policy"], snapshot["evidence"]
    if not isinstance(policy, dict) or policy.get("state") not in {"satisfied", "blocked", "unknown", "not_applicable"}:
        raise ValueError("invalid policy state")
    if not isinstance(evidence, dict) or not isinstance(evidence.get("complete"), bool) or not isinstance(evidence.get("fresh"), bool):
        raise ValueError("invalid evidence completeness/freshness")
    revision_match = evidence.get("head_sha") == snapshot["head_sha"] and evidence.get("base_sha") == snapshot["base_sha"]
    evidence_valid = evidence["complete"] and evidence["fresh"] and revision_match
    reasons = []
    if not evidence["complete"]: reasons.append("evidence_incomplete")
    if not evidence["fresh"]: reasons.append("evidence_stale")
    if not revision_match: reasons.append("revision_mismatch")
    if snapshot["lifecycle"] == "draft":
        disposition = "draft"
        reasons.append("draft_cannot_be_merged")
    elif snapshot["lifecycle"] == "closed":
        disposition = "closed"
    elif snapshot["lifecycle"] == "merged":
        disposition = "merged_unverified" if not evidence_valid else "merged_verified"
    elif not evidence_valid:
        disposition = "partial"
    elif snapshot["checks"] != "passed":
        disposition = "checks_pending" if snapshot["checks"] in {"pending", "queued"} else "checks_blocked"
        reasons.append("checks_not_passed")
    elif snapshot["review"] in {"none_requested", "requested", "pending", "changes_requested", "dismissed", "stale", "unknown"}:
        disposition = "awaiting_review" if snapshot["review"] in {"none_requested", "requested", "pending"} else "review_blocked"
        reasons.append("review_not_approved_or_not_proven")
    elif policy["state"] != "satisfied":
        disposition = "policy_blocked" if policy["state"] == "blocked" else "policy_unknown"
        reasons.append("policy_not_proven_satisfied")
    elif snapshot["mergeability"] != "mergeable":
        disposition = "mergeability_unknown" if snapshot["mergeability"] in {"unknown", "unavailable"} else "merge_blocked"
        reasons.append("mergeability_not_confirmed")
    else:
        disposition = "merge_ready"
    return {
        "repository_id": snapshot["repository_id"],
        "request_id": snapshot["request_id"],
        "head_sha": snapshot["head_sha"],
        "base_sha": snapshot["base_sha"],
        "dimensions": {
            "checks": snapshot["checks"], "review": snapshot["review"],
            "lifecycle": snapshot["lifecycle"], "mergeability": snapshot["mergeability"],
            "policy": policy["state"], "evidence": "fresh_complete" if evidence_valid else "incomplete_or_stale"
        },
        "overall_disposition": disposition,
        "reasons": sorted(set(reasons)),
        "checks_passed_is_check_only": snapshot["checks"] == "passed",
        "may_merge": disposition == "merge_ready",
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
