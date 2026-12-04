"""Offline, fail-closed verification assessment.

This module consumes observations; it performs no provider I/O, filesystem I/O,
authorization, or mutation. Writer acknowledgements are never independent proof.
"""
from datetime import datetime, timezone


_ALLOWED_STATUSES = {
    "success", "failure", "pending", "skipped", "cancelled",
    "neutral", "unavailable", "not_applicable",
}
_ALLOWED_SOURCE_KINDS = {
    "independent_readback", "writer_reported", "provider_status", "test_evidence",
}


def _timestamp(value):
    if not isinstance(value, str):
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        return None
    return parsed.astimezone(timezone.utc)


def assess_verification(document, *, expected_operation_id, expected_plan_digest,
                        expected_provider, expected_instance, expected_target,
                        now=None):
    """Assess already-collected observations against an immutable operation scope."""
    blockers = []
    if not isinstance(document, dict):
        document = {}
        blockers.append("invalid_document")
    now = now or datetime.now(timezone.utc)
    if now.tzinfo is None:
        raise ValueError("now must be timezone-aware")

    expected = {
        "operation_id": expected_operation_id,
        "plan_digest": expected_plan_digest,
        "provider": expected_provider,
        "instance": expected_instance,
        "target": expected_target,
    }
    for key, value in expected.items():
        if not isinstance(value, str) or not value:
            blockers.append("invalid_expected_" + key)
        elif document.get(key) != value:
            blockers.append("scope_mismatch_" + key)

    observations = document.get("observations", [])
    if not isinstance(observations, list) or not observations:
        observations = []
        blockers.append("missing_observations")

    seen = set()
    independent_success = False
    for item in observations:
        if not isinstance(item, dict):
            blockers.append("malformed_observation")
            continue
        check_id = item.get("check_id")
        if not isinstance(check_id, str) or not check_id:
            blockers.append("missing_check_id")
            continue
        if check_id in seen:
            blockers.append("duplicate_check_id:" + check_id)
        seen.add(check_id)

        status = item.get("status")
        if not isinstance(status, str) or status not in _ALLOWED_STATUSES:
            blockers.append("unknown_status:" + check_id)
        elif status != "success":
            blockers.append("non_success_status:" + check_id)

        source_kind = item.get("source_kind")
        if not isinstance(source_kind, str) or source_kind not in _ALLOWED_SOURCE_KINDS:
            blockers.append("unknown_source_kind:" + check_id)
        if not isinstance(item.get("evidence_ref"), str) or not item["evidence_ref"]:
            blockers.append("missing_evidence_ref:" + check_id)
        if not isinstance(item.get("collector"), str) or not item["collector"]:
            blockers.append("missing_collector:" + check_id)
        if not isinstance(item.get("source_revision"), str) or not item["source_revision"]:
            blockers.append("missing_source_revision:" + check_id)
        for field in ("expected_state", "observed_state"):
            if not isinstance(item.get(field), str) or not item[field]:
                blockers.append("missing_" + field + ":" + check_id)

        if item.get("redacted") is not True:
            blockers.append("unredacted_observation:" + check_id)

        observed_at = _timestamp(item.get("observed_at"))
        fresh_until = _timestamp(item.get("fresh_until"))
        if observed_at is None or fresh_until is None:
            blockers.append("invalid_timestamp:" + check_id)
        else:
            current = now.astimezone(timezone.utc)
            if observed_at > current or fresh_until < current or fresh_until < observed_at:
                blockers.append("stale_or_invalid_freshness:" + check_id)

        if source_kind == "independent_readback" and status == "success":
            independent_success = True
        elif source_kind == "writer_reported" and status == "success":
            blockers.append("writer_report_is_not_independent:" + check_id)

        if status == "not_applicable" and not (
            isinstance(item.get("applicability_rule"), str)
            and item.get("applicability_rule")
            and isinstance(item.get("applicability_reason"), str)
            and item.get("applicability_reason")
        ):
            blockers.append("unjustified_not_applicable:" + check_id)

    if not independent_success:
        blockers.append("independent_readback_missing")

    blockers = sorted(set(blockers))
    verified = not blockers
    return {
        "verification_state": "verified" if verified else "unverified",
        "verified": verified,
        "blockers": blockers,
        "verification_authority": "independent-verification-assessor",
        "protected_action_permitted": False,
    }
