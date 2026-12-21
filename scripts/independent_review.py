#!/usr/bin/env python3
"""Offline, deterministic evaluator for independent-review evidence.

This tool evaluates caller-supplied evidence only. It performs no provider API
calls, does not submit reviews, and cannot authorize merges or other actions.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path
from typing import Any

SHA_RE = re.compile(r"^[0-9a-f]{40}$|^[0-9a-f]{64}$")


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


def validate_request(request: Any) -> dict:
    root = require_object(request, "request")
    if set(root) != {"schema_version", "change", "policy", "reviews", "checks"}:
        raise ReviewRequestError("request_has_missing_or_unknown_top_level_fields")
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

    for review in data["reviews"]:
        reviewer = review["reviewer_id"]
        reason = None
        if not review["identity_verified"]:
            reason = "reviewer_identity_unverified"
            blocked = True
        elif reviewer == author:
            reason = "author_self_review_excluded"
        elif policy["exclude_contributors"] and reviewer in contributors:
            reason = "contributor_review_excluded"
        elif review["actor_type"] != "human" and not policy["allow_automation_reviewers"]:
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
