"""Deterministic, report-only reviewer eligibility and evidence evaluator.

This module does not request reviews, submit reviews, approve changes, or merge.
It consumes a caller-supplied snapshot; provider adapters remain read-only.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any


POLICY_PATH = Path(__file__).resolve().parents[1] / "config" / "reviewer-policy.example.json"
AUTOMATED_EVIDENCE_TYPES = {
    "ci", "dependabot", "code_scanning", "secret_scanning",
    "license", "provenance", "vouch",
}
BLOCKED_RISK_CLASSES = {
    "security_sensitive", "authorization_control", "workflow_privilege",
    "credential", "infrastructure_control", "data_loss", "production",
    "release_or_deployment", "mirror_propagation",
}


def evaluate(snapshot: dict[str, Any], policy: dict[str, Any] | None = None) -> dict[str, Any]:
    """Evaluate one immutable PR/MR snapshot without performing provider writes."""
    policy = policy or json.loads(POLICY_PATH.read_text(encoding="utf-8"))
    author = str(snapshot.get("author_login") or "").casefold()
    head_sha = str(snapshot.get("head_sha") or "")
    candidates = snapshot.get("reviewer_candidates") or []
    reviews = snapshot.get("reviews") or []
    evidence = snapshot.get("evidence") or []
    risks = set(snapshot.get("risk_classes") or [])

    exemption = policy.get("author_exemption") or {}
    exempt_logins = {str(value).casefold() for value in exemption.get("logins", [])}
    author_exempt = bool(author and author in exempt_logins and exemption.get("enabled") is True)

    eligible: list[dict[str, str]] = []
    rejected: list[dict[str, str]] = []
    for candidate in candidates:
        login = str(candidate.get("login") or "")
        reason = None
        if not login:
            reason = "missing_login"
        elif login.casefold() == author:
            reason = "author_conflict"
        elif candidate.get("conflicted") is True:
            reason = "declared_conflict"
        elif candidate.get("permission_verified") is not True:
            reason = "permission_unverified"
        elif candidate.get("eligible") is not True:
            reason = "not_eligible"
        if reason:
            rejected.append({"login": login, "reason": reason})
        else:
            eligible.append({"login": login, "reason": "eligible"})

    preferred = policy["defaults"]["default_reviewer_for_others_work"].casefold()
    eligible.sort(key=lambda item: (item["login"].casefold() != preferred, item["login"].casefold()))
    selected = eligible[0]["login"] if eligible else None

    independent_approvals = []
    for review in reviews:
        reviewer = str(review.get("reviewer_login") or "")
        if (
            str(review.get("state") or "").upper() == "APPROVED"
            and reviewer
            and reviewer.casefold() != author
            and review.get("permission_verified") is True
            and review.get("conflicted") is not True
            and review.get("commit_id") == head_sha
            and head_sha
        ):
            independent_approvals.append(reviewer)

    current_evidence = []
    stale_evidence = []
    for item in evidence:
        record = {
            "type": str(item.get("type") or "unknown"),
            "producer": str(item.get("producer") or "unknown"),
            "head_sha": str(item.get("head_sha") or ""),
        }
        if head_sha and record["head_sha"] == head_sha:
            current_evidence.append(record)
        else:
            stale_evidence.append(record)

    attestation = snapshot.get("self_attestation") or {}
    valid_attestation = (
        attestation.get("record_type") == "sole_contributor_attestation"
        and str(attestation.get("author_login") or "").casefold() == author
        and attestation.get("head_sha") == head_sha
        and bool(attestation.get("reason_no_reviewer"))
        and attestation.get("self_authored") is True
    )
    blocked_risks = sorted(risks & BLOCKED_RISK_CLASSES)
    if author_exempt:
        status = "author_exempt_but_other_gates_blocked" if blocked_risks else "author_exempt_review_not_required"
    elif independent_approvals:
        status = "independent_approval_observed"
    elif valid_attestation and not eligible and not blocked_risks:
        status = "sole_contributor_attestation_only"
    elif not eligible:
        status = "blocked_no_eligible_independent_reviewer"
    else:
        status = "review_required"

    return {
        "schema_version": "1.0.0",
        "policy_id": policy["policy_id"],
        "mode": "report_only",
        "repository": snapshot.get("repository"),
        "pull_request": snapshot.get("pull_request"),
        "author_login": snapshot.get("author_login"),
        "head_sha": head_sha,
        "preferred_reviewer": selected,
        "eligible_reviewers": [item["login"] for item in eligible],
        "rejected_reviewers": rejected,
        "independent_approvals": sorted(set(independent_approvals), key=str.casefold),
        "current_evidence": current_evidence,
        "stale_evidence": stale_evidence,
        "automated_evidence_is_human_approval": False,
        "vouch_is_approval": False,
        "sole_contributor_attestation_valid": valid_attestation,
        "independent_review_exempt": author_exempt,
        "review_required": not author_exempt and not bool(independent_approvals),
        "review_exemption_reason": exemption.get("reason") if author_exempt else None,
        "blocked_risk_classes": blocked_risks,
        "other_gates_clear": not bool(blocked_risks),
        "status": status,
        "merge_permitted": False,
        "provider_writes_performed": False,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("snapshot", type=Path, help="JSON PR/MR snapshot")
    args = parser.parse_args()
    snapshot = json.loads(args.snapshot.read_text(encoding="utf-8"))
    print(json.dumps(evaluate(snapshot), indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
