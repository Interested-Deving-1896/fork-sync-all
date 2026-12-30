#!/usr/bin/env python3
"""Offline, deterministic evaluator for independent-review evidence.

This tool evaluates caller-supplied evidence only. It performs no provider API
calls, does not submit reviews, and cannot authorize merges or other actions.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
import re
import sys
from pathlib import Path
from typing import Any

SHA_RE = re.compile(r"^[0-9a-f]{40}$|^[0-9a-f]{64}$")



REVIEW_INTENT_FIELDS = {"intent_version", "review_kinds", "review_mode", "review_scope",
    "expected_outputs", "required_actions", "completion_evidence"}
REVIEW_KINDS = {"code_quality", "security", "architecture", "dependencies", "licensing",
    "tests", "documentation", "policy_compliance", "provenance", "performance",
    "accessibility", "compatibility", "user_experience", "operational_readiness", "other"}
REVIEW_MODES = {"static_analysis", "semantic_review", "evidence_audit", "specialist_review",
    "human_review", "ai_review", "combined"}
REVIEW_SCOPES = {"changed_files", "pull_request_or_merge_request", "branch", "repository",
    "workflow", "release_candidate", "operation_plan"}
REVIEW_OUTPUTS = {"findings", "inline_comments", "general_comment", "change_request",
    "approval_recommendation", "readiness_report", "evidence_report", "remediation_plan"}
REQUIRED_ACTIONS = {"no_change", "comment", "inline_comment", "request_changes",
    "recommend_approval", "submit_approval", "branch_update", "commit_update",
    "rerun_validation", "respond_to_comments", "resolve_discussions",
    "request_independent_review", "assess_merge_readiness", "merge", "close"}
ACTION_BOUNDARIES = {
    "no_change": "report_only", "assess_merge_readiness": "report_only",
    "recommend_approval": "recommendation_only_never_provider_approval",
    "submit_approval": "eligible_human_reviewer_only_and_separate_authorization_required",
    "comment": "separate_operation_bound_1011_authorization_required",
    "inline_comment": "separate_operation_bound_1011_authorization_required",
    "request_changes": "separate_operation_bound_1011_authorization_required",
    "branch_update": "separate_1011_authorization_and_change_review_required",
    "commit_update": "separate_1011_authorization_and_change_review_required",
    "rerun_validation": "separate_operation_bound_1011_authorization_required",
    "respond_to_comments": "separate_operation_bound_1011_authorization_required",
    "resolve_discussions": "separate_operation_bound_1011_authorization_required",
    "request_independent_review": "separate_operation_bound_1011_authorization_required",
    "merge": "independent_human_approval_and_separate_1011_authorization_required",
    "close": "separate_operation_bound_1011_authorization_required"
}
ACTION_ACTORS = {
    "no_change": "reviewer_engine", "assess_merge_readiness": "readiness_engine",
    "recommend_approval": "reviewer_engine_recommendation_only",
    "submit_approval": "eligible_human_reviewer_only",
    "comment": "authorized_provider_executor_after_1011",
    "inline_comment": "authorized_provider_executor_after_1011",
    "request_changes": "authorized_provider_executor_after_1011",
    "branch_update": "authorized_change_executor_after_1011_and_review",
    "commit_update": "authorized_change_executor_after_1011_and_review",
    "rerun_validation": "authorized_workflow_executor_after_1011",
    "respond_to_comments": "authorized_human_or_agent_executor_after_1011",
    "resolve_discussions": "authorized_human_or_agent_executor_after_1011",
    "request_independent_review": "authorized_maintainer_or_reviewer_coordinator_after_1011",
    "merge": "authorized_human_maintainer_after_independent_approval_and_1011",
    "close": "authorized_human_or_provider_executor_after_1011"
}


def validate_review_intent(intent: Any) -> tuple[str, dict | None, list[dict], str | None]:
    if not isinstance(intent, dict) or set(intent) != REVIEW_INTENT_FIELDS:
        return "invalid", None, [], "review_intent_invalid_shape"
    if intent.get("intent_version") != "1.0.0":
        return "invalid", None, [], "review_intent_unsupported_version"
    for field, allowed in (("review_kinds", REVIEW_KINDS),
                           ("expected_outputs", REVIEW_OUTPUTS),
                           ("required_actions", REQUIRED_ACTIONS)):
        values = intent.get(field)
        if (not isinstance(values, list) or not values or
                any(not isinstance(v, str) or v not in allowed for v in values) or
                len(values) != len(set(values))):
            return "invalid", None, [], f"review_intent_invalid_{field}"
    if intent.get("review_mode") not in REVIEW_MODES:
        return "invalid", None, [], "review_intent_invalid_review_mode"
    if intent.get("review_scope") not in REVIEW_SCOPES:
        return "invalid", None, [], "review_intent_invalid_review_scope"
    evidence = intent.get("completion_evidence")
    if (not isinstance(evidence, list) or not evidence or
            any(not isinstance(v, str) or not v.strip() or len(v) > 200 for v in evidence) or
            len(evidence) != len(set(evidence))):
        return "invalid", None, [], "review_intent_invalid_completion_evidence"
    plan = [{"action": action, "execution_boundary": ACTION_BOUNDARIES[action],
             "permitted_actor": ACTION_ACTORS[action],
             "performed_by_independent_review_engine": False}
            for action in intent["required_actions"]]
    return "declared", intent, plan, None


class ReviewRequestError(ValueError):
    pass


def canonical_json(value: Any) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def require_object(value: Any, label: str) -> dict:
    if not isinstance(value, dict):
        raise ReviewRequestError(f"{label}_must_be_object")
    return value


def require_text(value: Any, label: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ReviewRequestError(f"{label}_must_be_nonempty_string")
    return value.strip()


def require_sha(value: Any, label: str) -> str:
    result = require_text(value, label)
    if not SHA_RE.fullmatch(result):
        raise ReviewRequestError(f"{label}_must_be_full_immutable_sha")
    return result


def parse_review_timestamp(value: str) -> datetime | None:
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except (TypeError, ValueError):
        return None
    if parsed.tzinfo is None:
        return None
    return parsed.astimezone(timezone.utc)


def validate_request(request: Any) -> dict:
    root = dict(require_object(request, "request"))
    required_root = {"schema_version", "change", "policy", "reviews", "checks"}
    if not required_root.issubset(root) or set(root) - required_root - {"review_intent"}:
        raise ReviewRequestError("request_has_missing_or_unknown_top_level_fields")
    if "review_intent" in root:
        intent_status, intent, action_plan, intent_error = validate_review_intent(root["review_intent"])
        if intent_error:
            raise ReviewRequestError(intent_error)
    else:
        intent_status, intent, action_plan = "not_declared", None, []
    if type(root["schema_version"]) is not int or root["schema_version"] != 1:
        raise ReviewRequestError("unsupported_schema_version")

    change = require_object(root["change"], "change")
    required_change = {"repository", "number", "base_sha", "head_sha", "changed_files", "author_id", "contributor_ids"}
    if set(change) != required_change:
        raise ReviewRequestError("change_has_missing_or_unknown_fields")
    require_text(change["repository"], "repository")
    if type(change["number"]) is not int or change["number"] < 1:
        raise ReviewRequestError("change_number_must_be_positive_integer")
    require_sha(change["base_sha"], "base_sha")
    require_sha(change["head_sha"], "head_sha")
    require_text(change["author_id"], "author_id")
    if not isinstance(change["changed_files"], list) or not change["changed_files"]:
        raise ReviewRequestError("changed_files_must_be_nonempty_array")
    if any(not isinstance(item, str) or not item.strip() for item in change["changed_files"]):
        raise ReviewRequestError("changed_files_must_contain_nonempty_strings")
    if change["changed_files"] != sorted(set(change["changed_files"])):
        raise ReviewRequestError("changed_files_must_be_sorted_and_unique")
    if not isinstance(change["contributor_ids"], list) or any(not isinstance(x, str) or not x.strip() for x in change["contributor_ids"]):
        raise ReviewRequestError("contributor_ids_must_be_array_of_nonempty_strings")

    policy = require_object(root["policy"], "policy")
    if set(policy) != {"version", "required_independent_reviewers", "exclude_contributors", "require_ci_success", "allow_automation_reviewers"}:
        raise ReviewRequestError("policy_has_missing_or_unknown_fields")
    require_text(policy["version"], "policy_version")
    if type(policy["required_independent_reviewers"]) is not int or policy["required_independent_reviewers"] < 1:
        raise ReviewRequestError("required_independent_reviewers_must_be_positive_integer")
    for key in ("exclude_contributors", "require_ci_success", "allow_automation_reviewers"):
        if type(policy[key]) is not bool:
            raise ReviewRequestError(f"{key}_must_be_boolean")
    if policy["exclude_contributors"] is not True:
        raise ReviewRequestError("exclude_contributors_must_be_true_for_independent_review")
    if policy["allow_automation_reviewers"] is not False:
        raise ReviewRequestError("allow_automation_reviewers_must_be_false_for_independent_review")

    if not isinstance(root["reviews"], list) or not isinstance(root["checks"], list):
        raise ReviewRequestError("reviews_and_checks_must_be_arrays")
    for index, review in enumerate(root["reviews"]):
        item = require_object(review, f"reviews_{index}")
        expected = {"reviewer_id", "actor_type", "state", "commit_sha", "submitted_at", "identity_verified"}
        if set(item) != expected:
            raise ReviewRequestError(f"reviews_{index}_has_missing_or_unknown_fields")
        require_text(item["reviewer_id"], f"reviews_{index}_reviewer_id")
        if item["actor_type"] not in ("human", "bot", "app", "agent"):
            raise ReviewRequestError(f"reviews_{index}_invalid_actor_type")
        if item["state"] not in ("approved", "changes_requested", "commented", "dismissed"):
            raise ReviewRequestError(f"reviews_{index}_invalid_state")
        require_sha(item["commit_sha"], f"reviews_{index}_commit_sha")
        require_text(item["submitted_at"], f"reviews_{index}_submitted_at")
        if parse_review_timestamp(item["submitted_at"]) is None:
            raise ReviewRequestError(f"reviews_{index}_submitted_at_must_be_timezone_aware")
        if type(item["identity_verified"]) is not bool:
            raise ReviewRequestError(f"reviews_{index}_identity_verified_must_be_boolean")
    for index, check in enumerate(root["checks"]):
        item = require_object(check, f"checks_{index}")
        expected = {"name", "conclusion", "head_sha", "required"}
        if set(item) != expected:
            raise ReviewRequestError(f"checks_{index}_has_missing_or_unknown_fields")
        require_text(item["name"], f"checks_{index}_name")
        if item["conclusion"] not in ("success", "failure", "cancelled", "skipped", "neutral", "pending"):
            raise ReviewRequestError(f"checks_{index}_invalid_conclusion")
        require_sha(item["head_sha"], f"checks_{index}_head_sha")
        if type(item["required"]) is not bool:
            raise ReviewRequestError(f"checks_{index}_required_must_be_boolean")
    root["_review_intent_status"] = intent_status
    root["_validated_review_intent"] = intent
    root["_required_action_plan"] = action_plan
    return root


def evaluate(request: Any) -> dict:
    data = validate_request(request)
    change, policy = data["change"], data["policy"]
    author = change["author_id"]
    contributors = set(change["contributor_ids"])
    head = change["head_sha"]
    reasons: list[str] = []
    eligible: dict[str, dict] = {}
    excluded: list[dict] = []
    blocked = False
    changes_requested = False

    latest_reviews: dict[str, dict] = {}
    ambiguous_latest_reviews: set[str] = set()
    for review in data["reviews"]:
        reviewer_id = review["reviewer_id"]
        previous = latest_reviews.get(reviewer_id)
        observed_at = parse_review_timestamp(review["submitted_at"])
        previous_at = parse_review_timestamp(previous["submitted_at"]) if previous else None
        if previous is None or observed_at > previous_at:
            latest_reviews[reviewer_id] = review
            ambiguous_latest_reviews.discard(reviewer_id)
        elif observed_at == previous_at:
            identity_fields = ("actor_type", "state", "commit_sha", "identity_verified")
            if any(review[field] != previous[field] for field in identity_fields):
                ambiguous_latest_reviews.add(reviewer_id)

    for reviewer_id in sorted(set(latest_reviews) | ambiguous_latest_reviews):
        if reviewer_id in ambiguous_latest_reviews:
            blocked = True
            excluded.append({
                "reviewer_id": reviewer_id,
                "reason": "ambiguous_latest_review_timestamp",
            })
            continue
        review = latest_reviews[reviewer_id]
        reviewer = review["reviewer_id"]
        reason = None
        if not review["identity_verified"]:
            reason = "reviewer_identity_unverified"
            blocked = True
        elif reviewer == author:
            reason = "author_self_review_excluded"
        elif reviewer in contributors:
            reason = "contributor_review_excluded"
        elif review["actor_type"] != "human":
            reason = "automation_reviewer_not_eligible"
        elif review["state"] == "dismissed":
            reason = "dismissed_review_ignored"
        elif review["commit_sha"] != head:
            reason = "stale_head_review_ignored"
        elif review["state"] == "changes_requested":
            changes_requested = True
            reason = "changes_requested_on_current_head"
        elif review["state"] != "approved":
            reason = "non_approval_review_not_counted"
        else:
            eligible[reviewer] = {
                "actor_type": review["actor_type"],
                "commit_sha": review["commit_sha"],
                "submitted_at": review["submitted_at"],
                "state": review["state"],
            }
        if reason:
            excluded.append({"reviewer_id": reviewer, "reason": reason})

    required_checks = [item for item in data["checks"] if item["required"]]
    failed_checks = []
    for check in required_checks:
        if check["head_sha"] != head:
            failed_checks.append({"name": check["name"], "reason": "check_head_mismatch"})
        elif check["conclusion"] != "success":
            failed_checks.append({"name": check["name"], "reason": f"check_{check['conclusion']}"})

    if changes_requested:
        disposition = "changes_requested"
        reasons.append("current_head_has_changes_requested_review")
    elif blocked:
        disposition = "blocked"
        reasons.append("reviewer_identity_or_provenance_unverified")
    elif len(eligible) < policy["required_independent_reviewers"]:
        disposition = "insufficient"
        reasons.append("independent_reviewer_count_below_policy")
    elif policy["require_ci_success"] and not required_checks:
        disposition = "insufficient"
        reasons.append("required_ci_evidence_missing")
    elif failed_checks:
        disposition = "insufficient"
        reasons.append("required_ci_evidence_not_successful_for_exact_head")
    else:
        disposition = "sufficient"
        reasons.append("independent_review_and_required_evidence_satisfied")

    packet = {
        "schema_version": 1,
        "disposition": disposition,
        "change": {
            "repository": change["repository"],
            "number": change["number"],
            "base_sha": change["base_sha"],
            "head_sha": head,
            "changed_files": change["changed_files"],
        },
        "policy_version": policy["version"],
        "required_independent_reviewers": policy["required_independent_reviewers"],
        "eligible_reviewers": [{"reviewer_id": key, **eligible[key]} for key in sorted(eligible)],
        "excluded_reviews": sorted(excluded, key=lambda item: (item["reviewer_id"], item["reason"])),
        "required_checks": required_checks,
        "failed_or_stale_checks": failed_checks,
        "reason_codes": reasons,
        "execution_enabled": False,
        "authorization_granted": False,
        "side_effects": "none",
        "evidence_validation_scope": "caller_supplied_claims_only",
        "provider_evidence_verified_by_engine": False,
        "authority_note": "Review disposition is evidence only; it grants no merge, dispatch, release, credential, mirror, or production authority and does not satisfy #1011.",
        "review_intent_status": data["_review_intent_status"],
        "review_intent": data["_validated_review_intent"],
        "required_action_plan": data["_required_action_plan"],
    }
    packet["decision_sha256"] = hashlib.sha256(canonical_json(packet)).hexdigest()
    return packet


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("request", type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args(argv)
    try:
        request = json.loads(args.request.read_text(encoding="utf-8"))
        result = evaluate(request)
    except (OSError, json.JSONDecodeError, ReviewRequestError) as exc:
        print(json.dumps({"error": str(exc), "execution_enabled": False, "side_effects": "none"}, sort_keys=True), file=sys.stderr)
        return 2
    rendered = json.dumps(result, sort_keys=True, indent=2) + "\n"
    if args.output:
        args.output.write_text(rendered, encoding="utf-8")
    else:
        sys.stdout.write(rendered)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
