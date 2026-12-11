"""Read-only FSA consumer for UAAPI ARRE fixture records.

No GitHub/GitLab calls, workflow dispatch, writes, registry registration or
credential access occur here. Verification is accepted only as a separate
fixture supplied by an existing verifier boundary; it is never inferred from
record kind, confidence or provenance alone.
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Iterable, Mapping


class RecallAdapterError(ValueError):
    """Raised when recall input is malformed or authorization is incomplete."""


def _time(value: Any, field: str) -> datetime:
    if not isinstance(value, str):
        raise RecallAdapterError(f"{field} must be timezone-aware ISO-8601")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        raise RecallAdapterError(f"{field} must be timezone-aware ISO-8601") from None
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise RecallAdapterError(f"{field} must be timezone-aware ISO-8601")
    return parsed.astimezone(timezone.utc)


def recall_project_context(
    records: Iterable[Mapping[str, Any]],
    *,
    authorized_scope: str,
    now: str,
    max_age_seconds: int = 30 * 86400,
    verification_evidence: Mapping[str, Mapping[str, Any]] | None = None,
) -> list[dict[str, Any]]:
    """Return exact-scope, provenance-bearing records with explicit evidence state."""
    if not isinstance(authorized_scope, str) or not authorized_scope.strip():
        raise RecallAdapterError("an exact authorized scope is required")
    instant = _time(now, "now")
    if isinstance(max_age_seconds, bool) or not isinstance(max_age_seconds, int) or max_age_seconds < 0:
        raise RecallAdapterError("max_age_seconds must be a non-negative integer")
    verification_evidence = verification_evidence or {}
    if not isinstance(verification_evidence, Mapping):
        raise RecallAdapterError("verification_evidence must be a mapping")

    selected: dict[str, dict[str, Any]] = {}
    for source in records:
        if not isinstance(source, Mapping):
            raise RecallAdapterError("record must be an object")
        record = dict(source)
        if record.get("scope") != authorized_scope:
            continue
        record_id = record.get("id")
        kind = record.get("kind")
        provenance = record.get("provenance")
        if not isinstance(record_id, str) or not record_id.strip():
            raise RecallAdapterError("record ID is required")
        if kind not in {"fact", "decision", "proposal", "inference", "outcome", "unresolved"}:
            raise RecallAdapterError("unsupported record kind")
        if not isinstance(record.get("content"), str) or not record["content"].strip():
            raise RecallAdapterError("record content is required")
        if not isinstance(provenance, Mapping) or not isinstance(provenance.get("source"), str) or not provenance["source"].strip():
            raise RecallAdapterError("provenance.source is required")
        observed = _time(provenance.get("observed_at"), "provenance.observed_at")
        if "schema_version" in record:
            owner = record.get("owner")
            dimensions = record.get("scope_dimensions")
            retention = record.get("retention")
            revision = record.get("revision")
            if record.get("schema_version") != "arre.record.v1" or isinstance(revision, bool) or not isinstance(revision, int) or revision < 1:
                raise RecallAdapterError("unsupported or invalid versioned record identity")
            if not isinstance(owner, Mapping) or not isinstance(owner.get("principal"), str) or not owner["principal"].strip():
                raise RecallAdapterError("versioned record owner is invalid")
            if not isinstance(dimensions, Mapping) or not dimensions or not all(isinstance(v, str) and v.strip() for v in dimensions.values()):
                raise RecallAdapterError("versioned record scope dimensions are invalid")
            if not isinstance(retention, Mapping) or retention.get("policy") not in {"explicit", "ephemeral"} or not isinstance(retention.get("consent_recorded_at"), str):
                raise RecallAdapterError("versioned record retention metadata is invalid")
            if record.get("lifecycle") not in {"active", "expired", "forgotten"}:
                raise RecallAdapterError("versioned record lifecycle is invalid")
            if record["lifecycle"] != "active":
                continue
            expiry = retention.get("expires_at")
            if expiry and _time(expiry, "retention.expires_at") <= instant:
                continue
        age = max(0.0, (instant - observed).total_seconds())
        evidence = verification_evidence.get(record_id)
        verified = False
        if evidence is not None:
            if not isinstance(evidence, Mapping):
                raise RecallAdapterError("verification evidence must be an object")
            verifier = evidence.get("verifier")
            evidence_ref = evidence.get("evidence_ref")
            verified_at = _time(evidence.get("verified_at"), "verification.verified_at")
            if not isinstance(verifier, str) or not verifier.strip() or not isinstance(evidence_ref, str) or not evidence_ref.strip():
                raise RecallAdapterError("verification evidence requires verifier and evidence_ref")
            if verified_at < observed:
                raise RecallAdapterError("verification cannot predate the observed record")
            if verified_at > instant:
                raise RecallAdapterError("verification timestamp cannot be in the future")
            quality = record.get("quality", {})
            complete = "quality" not in record or (isinstance(quality, Mapping) and quality.get("completeness") == "complete")
            age = max(0.0, (instant - observed).total_seconds())
            verified = kind == "outcome" and age <= max_age_seconds and complete
        result = {
            "record": record,
            "stale": age > max_age_seconds,
            "age_seconds": age,
            "verified_execution": verified,
            "verification": dict(evidence) if verified else None,
        }
        if record_id in selected and selected[record_id] != result:
            raise RecallAdapterError("conflicting duplicate record ID")
        selected[record_id] = result
    return [selected[key] for key in sorted(selected)]



