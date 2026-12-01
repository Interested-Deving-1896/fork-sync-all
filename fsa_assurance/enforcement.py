"""Offline, fail-closed assessment of protected-writer coverage.

This module assesses supplied inventory/evidence only. It performs no provider
I/O, filesystem I/O, authorization, dispatch, or mutation. A ready assessment
never grants permission and is not proof that a guard is active in production.
"""
from datetime import datetime, timezone


_ALLOWED_COVERAGE = {
    "verified_guard", "unverified_guard", "unguarded", "unavailable",
    "not_applicable",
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


def assess_enforcement(document, *, expected_provider, expected_instance,
                       expected_resource, expected_action, expected_source_revision,
                       expected_policy_revision, expected_writer_ids, now=None):
    """Assess whether every expected writer has evidenced guard coverage."""
    blockers = []
    malformed = False
    if not isinstance(document, dict):
        document = {}
        blockers.append("invalid_document")
        malformed = True

    now = now or datetime.now(timezone.utc)
    if not isinstance(now, datetime) or now.tzinfo is None:
        raise ValueError("now must be a timezone-aware datetime")
    current = now.astimezone(timezone.utc)

    expected_subject = {
        "provider": expected_provider,
        "instance": expected_instance,
        "resource": expected_resource,
        "action": expected_action,
    }
    subject = document.get("subject")
    if not isinstance(subject, dict):
        subject = {}
        blockers.append("invalid_subject")
        malformed = True
    for key, value in expected_subject.items():
        if not isinstance(value, str) or not value:
            blockers.append("invalid_expected_" + key)
            malformed = True
        elif subject.get(key) != value:
            blockers.append("scope_mismatch_" + key)
            malformed = True

    if document.get("authorization_authority") != "global-authorization-gate-1011":
        blockers.append("invalid_authorization_authority")
        malformed = True
    if document.get("redacted") is not True:
        blockers.append("unredacted_assessment")
        malformed = True
    if document.get("protected_action_permitted") is not False:
        blockers.append("assessment_must_not_grant_permission")
        malformed = True

    if not isinstance(expected_source_revision, str) or not expected_source_revision:
        blockers.append("invalid_expected_source_revision")
        malformed = True
    elif document.get("source_revision") != expected_source_revision:
        blockers.append("scope_mismatch_source_revision")
        malformed = True

    if not isinstance(expected_policy_revision, str) or not expected_policy_revision:
        blockers.append("invalid_expected_policy_revision")
        malformed = True
    elif document.get("policy_revision") != expected_policy_revision:
        blockers.append("scope_mismatch_policy_revision")
        malformed = True

    if not isinstance(expected_writer_ids, (list, tuple)) or not expected_writer_ids:
        expected_ids = []
        blockers.append("invalid_expected_writer_inventory")
        malformed = True
    else:
        expected_ids = list(expected_writer_ids)
        if any(not isinstance(item, str) or not item for item in expected_ids):
            blockers.append("invalid_expected_writer_id")
            malformed = True
        if len(set(item for item in expected_ids if isinstance(item, str))) != len(expected_ids):
            blockers.append("duplicate_expected_writer_id")
            malformed = True

    coverage = document.get("writer_coverage")
    if not isinstance(coverage, list):
        coverage = []
        blockers.append("invalid_writer_coverage")
        malformed = True

    by_id = {}
    blocked = False
    for item in coverage:
        if not isinstance(item, dict):
            blockers.append("malformed_writer_coverage")
            malformed = True
            continue
        writer_id = item.get("writer_id")
        if not isinstance(writer_id, str) or not writer_id:
            blockers.append("missing_writer_id")
            malformed = True
            continue
        if writer_id in by_id:
            blockers.append("duplicate_writer_id:" + writer_id)
            malformed = True
        by_id[writer_id] = item
        if not isinstance(item.get("owner"), str) or not item["owner"]:
            blockers.append("missing_writer_owner:" + writer_id)
            malformed = True

        state = item.get("coverage_state")
        if not isinstance(state, str) or state not in _ALLOWED_COVERAGE:
            blockers.append("unknown_coverage_state:" + writer_id)
            malformed = True
            continue

        if state == "verified_guard":
            refs = item.get("evidence_refs")
            if not isinstance(refs, list) or not refs or any(
                not isinstance(ref, str) or not ref for ref in refs
            ):
                blockers.append("missing_guard_evidence:" + writer_id)
                malformed = True
            guard_revision = item.get("guard_revision")
            if guard_revision != expected_source_revision:
                blockers.append("guard_revision_mismatch:" + writer_id)
                malformed = True
            observed_at = _timestamp(item.get("evidence_observed_at"))
            fresh_until = _timestamp(item.get("evidence_fresh_until"))
            if observed_at is None or fresh_until is None:
                blockers.append("invalid_guard_evidence_timestamp:" + writer_id)
                malformed = True
            elif observed_at > current or fresh_until < current or fresh_until < observed_at:
                blockers.append("stale_guard_evidence:" + writer_id)
                blocked = True

        elif state == "not_applicable":
            if not (
                isinstance(item.get("applicability_rule"), str)
                and item["applicability_rule"]
                and isinstance(item.get("applicability_reason"), str)
                and item["applicability_reason"]
            ):
                blockers.append("unjustified_not_applicable:" + writer_id)
                malformed = True

        else:
            blockers.append(state + "_writer:" + writer_id)
            blocked = True

    valid_expected_ids = [
        writer_id for writer_id in expected_ids
        if isinstance(writer_id, str) and writer_id
    ]
    for writer_id in valid_expected_ids:
        if writer_id not in by_id:
            blockers.append("missing_writer_coverage:" + writer_id)
            malformed = True
    for writer_id in by_id:
        if writer_id not in expected_ids:
            blockers.append("unexpected_writer_coverage:" + writer_id)
            malformed = True

    blockers = sorted(set(blockers))
    if malformed:
        state = "unknown"
    elif blocked:
        state = "blocked"
    else:
        state = "ready_for_separately_authorized_activation"

    return {
        "enforcement_state": state,
        "blockers": blockers,
        "expected_writer_count": len(expected_ids),
        "observed_writer_count": len(by_id),
        "authorization_authority": "global-authorization-gate-1011",
        "protected_action_permitted": False,
    }
