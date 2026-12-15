"""Deterministic, offline validation and readiness projection for reviewer evidence.

This module is report-only. It does not call providers, request reviews, approve,
merge, dispatch workflows, or authorize mutations.
"""
from __future__ import annotations

from datetime import datetime
from typing import Any, Iterable


EVIDENCE_CLASSES = {"contributor_self_review", "human_review", "ai_agent_review"}
HUMAN_DECISIONS = {"comment", "request_changes", "recommend_approve", "approve", "none"}
AI_DECISIONS = {"comment", "request_changes", "recommend_approve", "none"}
ATTESTATION_FIELDS = {
    "purpose", "files_changed", "rationale", "assumptions", "risks",
    "tests", "limitations", "follow_ups",
}
POLICY_FIELDS = {
    "schema_version", "policy_version", "required_independent_human_reviews",
    "required_ai_reviews", "required_self_review", "waiver_policy",
}
RECORD_FIELDS = {
    "schema_version", "evidence_id", "evidence_class", "repository", "change",
    "reviewer", "scope", "policy_version", "prompt_version", "input_digest",
    "output_digest", "observed_at", "status", "decision", "findings",
    "attestation", "provenance",
}


def _nonempty(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


def validate_policy(policy: Any) -> list[str]:
    """Validate the complete supported policy contract without truthy coercion."""
    if not isinstance(policy, dict):
        return ["invalid_review_policy"]
    errors: list[str] = []
    if set(policy) - POLICY_FIELDS:
        errors.append("invalid_review_policy:unknown_fields")
    if policy.get("schema_version") != "1.0" or not _nonempty(policy.get("policy_version")):
        errors.append("invalid_review_policy:version")
    for key, default in (
        ("required_independent_human_reviews", 1),
        ("required_ai_reviews", 0),
    ):
        value = policy.get(key, default)
        if not isinstance(value, int) or isinstance(value, bool) or value < 0:
            errors.append(f"invalid_review_policy:{key}")
    if "required_self_review" in policy and not isinstance(policy["required_self_review"], bool):
        errors.append("invalid_review_policy:required_self_review")
    if policy.get("waiver_policy", "disabled") != "disabled":
        errors.append("invalid_review_policy:waiver_policy")
    return sorted(set(errors))


def _valid_datetime(value: Any) -> bool:
    if not _nonempty(value):
        return False
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        return "T" in value and parsed.tzinfo is not None
    except (TypeError, ValueError):
        return False


def _validate_string_array(value: Any, *, unique: bool = False) -> bool:
    if not isinstance(value, list) or any(not _nonempty(item) for item in value):
        return False
    return not unique or len(value) == len(set(value))


def validate_evidence(record: dict[str, Any], expected: dict[str, Any] | None = None) -> list[str]:
    """Return stable validation errors; an empty list means locally valid evidence."""
    if not isinstance(record, dict):
        return ["invalid:record"]
    errors: list[str] = []
    required = (
        "schema_version", "evidence_id", "evidence_class", "repository", "change",
        "reviewer", "scope", "policy_version", "observed_at", "status",
    )
    for key in required:
        if key not in record:
            errors.append(f"missing:{key}")
    if set(record) - RECORD_FIELDS:
        errors.append("invalid:unknown_fields")
    if errors:
        return sorted(set(errors))
    if record["schema_version"] != "1.0":
        errors.append("unsupported_schema_version")
    if not _nonempty(record["evidence_id"]):
        errors.append("invalid:evidence_id")
    kind = record["evidence_class"]
    if not isinstance(kind, str) or kind not in EVIDENCE_CLASSES:
        errors.append("unknown_evidence_class")
        return sorted(set(errors))

    repo, change, reviewer = record["repository"], record["change"], record["reviewer"]
    if not isinstance(repo, dict) or set(repo) - {"provider", "host", "owner", "name"}:
        errors.append("invalid:repository")
    for key in ("provider", "host", "owner", "name"):
        if not isinstance(repo, dict) or not _nonempty(repo.get(key)):
            errors.append(f"invalid:repository.{key}")
    if isinstance(repo, dict) and not (isinstance(repo.get("host"), str) and "." in repo["host"]):
        errors.append("invalid:repository.host")

    if not isinstance(change, dict) or set(change) - {"kind", "id", "base_sha", "head_sha"}:
        errors.append("invalid:change")
    for key in ("kind", "id", "base_sha", "head_sha"):
        if not isinstance(change, dict) or not _nonempty(change.get(key)):
            errors.append(f"invalid:change.{key}")
    if isinstance(change, dict):
        if not isinstance(change.get("kind"), str) or change.get("kind") not in {"pull_request", "merge_request"}:
            errors.append("invalid:change.kind")
        for key in ("base_sha", "head_sha"):
            value = change.get(key, "")
            if not isinstance(value, str) or len(value) not in (40, 64) or any(c not in "0123456789abcdefABCDEF" for c in value):
                errors.append(f"invalid:change.{key}")

    expected_reviewer_type = "agent" if kind == "ai_agent_review" else "human"
    if not isinstance(reviewer, dict) or set(reviewer) - {"type", "id", "provider", "model", "adapter_version"}:
        errors.append("invalid:reviewer")
    if not isinstance(reviewer, dict) or reviewer.get("type") != expected_reviewer_type or not _nonempty(reviewer.get("id")):
        errors.append("invalid:reviewer_identity_or_class")
    if not isinstance(record["scope"], list) or not _validate_string_array(record["scope"], unique=True) or not record["scope"]:
        errors.append("invalid:scope")
    if not _nonempty(record["policy_version"]):
        errors.append("invalid:policy_version")
    if not _valid_datetime(record["observed_at"]):
        errors.append("invalid:observed_at")
    if not isinstance(record["status"], str) or record["status"] not in {"submitted", "completed", "failed", "stale", "incomplete"}:
        errors.append("invalid:status")
    decision = record.get("decision", "none")
    if not isinstance(decision, str) or decision not in (AI_DECISIONS if kind == "ai_agent_review" else HUMAN_DECISIONS):
        errors.append("ai_cannot_issue_human_approval" if kind == "ai_agent_review" else "invalid:decision")

    attestation = record.get("attestation")
    if kind == "contributor_self_review" and not isinstance(attestation, dict):
        errors.append("incomplete_self_review_attestation")
    if "attestation" in record:
        if not isinstance(attestation, dict) or set(attestation) != ATTESTATION_FIELDS:
            errors.append("invalid:attestation")
        else:
            for key in ("purpose", "rationale"):
                if not _nonempty(attestation.get(key)):
                    errors.append("invalid:attestation." + key)
            for key in ATTESTATION_FIELDS - {"purpose", "rationale"}:
                if not _validate_string_array(attestation.get(key)):
                    errors.append("invalid:attestation." + key)

    if isinstance(reviewer, dict):
        for key in ("provider", "model", "adapter_version"):
            if key in reviewer and not isinstance(reviewer[key], str):
                errors.append(f"invalid:reviewer.{key}")
    if "prompt_version" in record and not isinstance(record["prompt_version"], str):
        errors.append("invalid:prompt_version")
    for key in ("input_digest", "output_digest"):
        if key in record:
            value = record[key]
            if not isinstance(value, str) or len(value) != 64 or any(c not in "0123456789abcdefABCDEF" for c in value):
                errors.append(f"invalid:{key}")
    if "provenance" in record and not isinstance(record["provenance"], dict):
        errors.append("invalid:provenance")

    if kind == "ai_agent_review":
        if isinstance(reviewer, dict):
            for key in ("provider", "model", "adapter_version"):
                if not _nonempty(reviewer.get(key, "")):
                    errors.append(f"missing:reviewer.{key}")
        for key in ("prompt_version", "input_digest", "output_digest"):
            if not _nonempty(record.get(key, "")):
                errors.append(f"missing:{key}")
    findings = record.get("findings", [])
    if not isinstance(findings, list):
        errors.append("invalid:findings")
    else:
        for finding in findings:
            allowed = {"severity", "confidence", "path", "line", "summary", "evidence_refs", "suggested_tests", "uncertainty"}
            if not isinstance(finding, dict) or set(finding) - allowed or not {"severity", "confidence", "summary"}.issubset(finding):
                errors.append("invalid:finding")
                continue
            if not isinstance(finding.get("severity"), str) or finding.get("severity") not in {"info", "low", "medium", "high", "critical"}:
                errors.append("invalid:finding.severity")
            confidence = finding.get("confidence")
            if not isinstance(confidence, (int, float)) or isinstance(confidence, bool) or not 0 <= confidence <= 1:
                errors.append("invalid:finding.confidence")
            if not _nonempty(finding.get("summary")):
                errors.append("invalid:finding.summary")
            if "line" in finding and (not isinstance(finding["line"], int) or isinstance(finding["line"], bool) or finding["line"] < 1):
                errors.append("invalid:finding.line")
            for key in ("evidence_refs", "suggested_tests"):
                if key in finding and not _validate_string_array(finding[key]):
                    errors.append(f"invalid:finding.{key}")

    if expected is not None:
        if not isinstance(expected, dict):
            errors.append("invalid:expected_binding")
        else:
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
    policy_errors = validate_policy(policy)
    expected_errors = [] if isinstance(expected, dict) else ["invalid_expected_binding"]
    if isinstance(records, (str, bytes, dict)) or records is None:
        record_list = []
        input_errors = ["invalid_evidence_collection"]
    else:
        try:
            record_list = list(records)
            input_errors = []
        except Exception:
            record_list = []
            input_errors = ["invalid_evidence_collection"]

    valid: list[dict[str, Any]] = []
    rejected: list[dict[str, Any]] = []
    for record in record_list:
        errors = validate_evidence(record, expected if isinstance(expected, dict) else None)
        if errors or not isinstance(record, dict) or record.get("status") != "completed":
            evidence_id = record.get("evidence_id") if isinstance(record, dict) else None
            rejected.append({"evidence_id": evidence_id, "errors": errors or ["not_completed"]})
        else:
            valid.append(record)

    contributor_ids = expected.get("contributor_ids", []) if isinstance(expected, dict) else []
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
    required_humans = policy.get("required_independent_human_reviews", 1) if isinstance(policy, dict) else 1
    required_ai = policy.get("required_ai_reviews", 0) if isinstance(policy, dict) else 0
    missing = list(policy_errors) + expected_errors + input_errors
    if policy_errors:
        required_humans = required_ai = 0
    if isinstance(policy, dict) and policy.get("required_self_review", True) is True and contributors:
        if not contributors.issubset(self_reviewers):
            missing.append("contributor_self_review")
    if isinstance(required_humans, int) and not isinstance(required_humans, bool) and len(independent_humans) < required_humans:
        missing.append("independent_human_review")
    if isinstance(required_ai, int) and not isinstance(required_ai, bool) and len(ai_reviews) < required_ai:
        missing.append("ai_agent_review")
    return {
        "schema_version": "1.0",
        "mode": "report_only",
        "readiness": "incomplete" if missing or rejected else "evidence_complete",
        "missing_obligations": sorted(set(missing)),
        "accepted_evidence_ids": sorted(r["evidence_id"] for r in valid),
        "rejected_evidence": sorted(rejected, key=lambda x: str(x["evidence_id"])),
        "independent_human_review_count": len(independent_humans),
        "ai_review_count": len(ai_reviews),
        "authorization": "not_evaluated",
        "approval_granted": False,
        "merge_permitted": False,
    }
