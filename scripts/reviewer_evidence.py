"""Deterministic, offline validation and readiness projection for reviewer evidence.

This module is report-only. It does not call providers, request reviews, approve,
merge, dispatch workflows, or authorize mutations.
"""
from __future__ import annotations

from typing import Any, Iterable


EVIDENCE_CLASSES = {"contributor_self_review", "human_review", "ai_agent_review"}
HUMAN_DECISIONS = {"comment", "request_changes", "recommend_approve", "approve", "none"}
AI_DECISIONS = {"comment", "request_changes", "recommend_approve", "none"}
ATTESTATION_FIELDS = {
    "purpose", "files_changed", "rationale", "assumptions", "risks",
    "tests", "limitations", "follow_ups",
}


def _nonempty(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


def validate_evidence(record: dict[str, Any], expected: dict[str, Any] | None = None) -> list[str]:
    """Return stable validation errors; an empty list means locally valid evidence."""
    errors: list[str] = []
    if not isinstance(record, dict):
        return ["invalid:record"]
    required = (
        "schema_version", "evidence_id", "evidence_class", "repository", "change",
        "reviewer", "scope", "policy_version", "observed_at", "status",
    )
    for key in required:
        if key not in record:
            errors.append(f"missing:{key}")
    if errors:
        return errors
    if record["schema_version"] != "1.0":
        errors.append("unsupported_schema_version")
    kind = record["evidence_class"]
    if kind not in EVIDENCE_CLASSES:
        errors.append("unknown_evidence_class")
        return errors
    repo = record["repository"]
    change = record["change"]
    reviewer = record["reviewer"]
    for key in ("provider", "host", "owner", "name"):
        if not isinstance(repo, dict) or not _nonempty(repo.get(key)):
            errors.append(f"invalid:repository.{key}")
    for key in ("kind", "id", "base_sha", "head_sha"):
        if not isinstance(change, dict) or not _nonempty(change.get(key)):
            errors.append(f"invalid:change.{key}")
    if isinstance(change, dict) and change.get("kind") not in {"pull_request", "merge_request"}:
        errors.append("invalid:change.kind")
    if isinstance(change, dict):
        for key in ("base_sha", "head_sha"):
            value = change.get(key, "")
            if not isinstance(value, str) or len(value) not in (40, 64) or any(c not in "0123456789abcdefABCDEF" for c in value):
                errors.append(f"invalid:change.{key}")
    expected_reviewer_type = "agent" if kind == "ai_agent_review" else "human"
    if not isinstance(reviewer, dict) or reviewer.get("type") != expected_reviewer_type or not _nonempty(reviewer.get("id")):
        errors.append("invalid:reviewer_identity_or_class")
    if not isinstance(record["scope"], list) or not record["scope"] or any(not _nonempty(x) for x in record["scope"]):
        errors.append("invalid:scope")
    if not _nonempty(record["policy_version"]):
        errors.append("invalid:policy_version")
    if record["status"] not in {"submitted", "completed", "failed", "stale", "incomplete"}:
        errors.append("invalid:status")
    decision = record.get("decision", "none")
    if kind == "ai_agent_review" and decision not in AI_DECISIONS:
        errors.append("ai_cannot_issue_human_approval")
    if kind == "contributor_self_review":
        attestation = record.get("attestation")
        if not isinstance(attestation, dict) or not ATTESTATION_FIELDS.issubset(attestation):
            errors.append("incomplete_self_review_attestation")
        elif any(not _nonempty(attestation.get(k)) for k in ("purpose", "rationale")):
            errors.append("incomplete_self_review_attestation")
    if kind == "ai_agent_review":
        if isinstance(reviewer, dict):
            for key in ("provider", "model", "adapter_version"):
                if not _nonempty(reviewer.get(key, "")):
                    errors.append(f"missing:reviewer.{key}")
        for key in ("prompt_version", "input_digest", "output_digest"):
            if not _nonempty(record.get(key, "")):
                errors.append(f"missing:{key}")
    if expected:
        for key in ("repository", "change", "policy_version"):
            if key in expected and record.get(key) != expected[key]:
                errors.append(f"binding_mismatch:{key}")
        if isinstance(change, dict):
            if expected.get("head_sha") and change.get("head_sha") != expected["head_sha"]:
                errors.append("stale:head_sha")
            if expected.get("base_sha") and change.get("base_sha") != expected["base_sha"]:
                errors.append("stale:base_sha")
    return sorted(set(errors))


def review_readiness(
    records: Iterable[dict[str, Any]],
    expected: dict[str, Any],
    policy: dict[str, Any],
) -> dict[str, Any]:
    """Build a deterministic report-only readiness result; never grants approval."""
    valid: list[dict[str, Any]] = []
    rejected: list[dict[str, Any]] = []
    for record in records:
        errors = validate_evidence(record, expected)
        if errors or record.get("status") != "completed":
            rejected.append({"evidence_id": record.get("evidence_id"), "errors": errors or ["not_completed"]})
        else:
            valid.append(record)

    contributor_ids = expected.get("contributor_ids", [])
    contributors = {value for value in contributor_ids if _nonempty(value)} if isinstance(contributor_ids, list) else set()
    self_reviewers = {
        r["reviewer"]["id"] for r in valid
        if r["evidence_class"] == "contributor_self_review"
    }
    contributors.update(self_reviewers)
    independent_humans = {
        r["reviewer"]["id"] for r in valid
        if r["evidence_class"] == "human_review"
        and r.get("decision", "none") in {"approve", "comment", "request_changes"}
        and r["reviewer"]["id"] not in contributors
    }
    ai_reviews = [r for r in valid if r["evidence_class"] == "ai_agent_review"]
    required_humans = policy.get("required_independent_human_reviews", 1)
    required_ai = policy.get("required_ai_reviews", 0)
    if (not isinstance(required_humans, int) or isinstance(required_humans, bool)
            or required_humans < 0 or not isinstance(required_ai, int)
            or isinstance(required_ai, bool) or required_ai < 0):
        missing = ["invalid_review_policy"]
        required_humans = required_ai = 0
    else:
        missing = []
    if policy.get("required_self_review", True) and contributors:
        if not contributors.issubset(self_reviewers):
            missing.append("contributor_self_review")
    if len(independent_humans) < required_humans:
        missing.append("independent_human_review")
    if len(ai_reviews) < required_ai:
        missing.append("ai_agent_review")
    return {
        "schema_version": "1.0",
        "mode": "report_only",
        "readiness": "incomplete" if missing or rejected else "evidence_complete",
        "missing_obligations": missing,
        "accepted_evidence_ids": sorted(r["evidence_id"] for r in valid),
        "rejected_evidence": sorted(rejected, key=lambda x: str(x["evidence_id"])),
        "independent_human_review_count": len(independent_humans),
        "ai_review_count": len(ai_reviews),
        "authorization": "not_evaluated",
        "approval_granted": False,
        "merge_permitted": False,
    }
