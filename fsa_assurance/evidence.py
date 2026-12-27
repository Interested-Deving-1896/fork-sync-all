"""Pure, fail-closed readiness assessment for FSA integration evidence."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Mapping

NON_SUCCESS = ("failure", "skipped", "pending", "cancelled", "timed_out", "neutral", "unavailable")


def _parse_time(value: Any) -> datetime | None:
    if not isinstance(value, str) or not value:
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        return None
    return parsed.astimezone(timezone.utc)


def assess_readiness(
    evidence: Mapping[str, Any],
    *,
    expected_commit: str,
    now: datetime | None = None,
    expected_target: str | None = None,
    expected_environment: str | None = None,
    expected_policy_revision: str | None = None,
) -> dict[str, Any]:
    """Assess revision-pinned evidence; this function never authorizes actions."""
    blockers: list[str] = []
    if not isinstance(evidence, Mapping):
        evidence = {}
        blockers.append("invalid_evidence_document")
    subject = evidence.get("subject")
    if not isinstance(subject, Mapping):
        subject = {}
        blockers.append("invalid_subject")
    if subject.get("commit_sha") != expected_commit:
        blockers.append("subject_commit_mismatch")

    for field, expected in (
        ("target", expected_target),
        ("environment", expected_environment),
        ("policy_revision", expected_policy_revision),
    ):
        if expected is not None and subject.get(field) != expected:
            blockers.append(f"subject_{field}_mismatch")

    required = evidence.get("required_checks")
    observations = evidence.get("observations")
    if not isinstance(required, list) or not required:
        required = []
        blockers.append("missing_required_checks")
    if not isinstance(observations, list):
        observations = []
        blockers.append("invalid_observations")

    required_by_id: dict[str, Mapping[str, Any]] = {}
    for item in required:
        if not isinstance(item, Mapping):
            blockers.append("malformed_required_check")
            continue
        check_id = item.get("check_id")
        if not isinstance(check_id, str) or not check_id:
            blockers.append("malformed_required_check_id")
            continue
        if check_id in required_by_id:
            blockers.append(f"duplicate_required_check:{check_id}")
            continue
        applicability = item.get("applicability")
        if applicability not in ("required", "not_applicable"):
            blockers.append(f"invalid_applicability:{check_id}")
        elif applicability == "not_applicable" and not (
            isinstance(item.get("applicability_rule"), str)
            and item.get("applicability_rule").strip()
            and isinstance(item.get("reason"), str)
            and item.get("reason").strip()
        ):
            blockers.append(f"unjustified_not_applicable:{check_id}")
        required_by_id[check_id] = item

    observed_by_id: dict[str, Mapping[str, Any]] = {}
    for item in observations:
        if not isinstance(item, Mapping):
            blockers.append("malformed_observation")
            continue
        check_id = item.get("check_id")
        if not isinstance(check_id, str) or not check_id:
            blockers.append("malformed_observation_id")
            continue
        if check_id in observed_by_id:
            blockers.append(f"duplicate_observation:{check_id}")
            continue
        observed_by_id[check_id] = item

    instant = now or datetime.now(timezone.utc)
    if instant.tzinfo is None:
        raise ValueError("now must be timezone-aware")
    instant = instant.astimezone(timezone.utc)

    for check_id, requirement in required_by_id.items():
        if requirement.get("applicability") == "not_applicable":
            continue
        observation = observed_by_id.get(check_id)
        if observation is None:
            blockers.append(f"missing_observation:{check_id}")
            continue
        if observation.get("commit_sha") != expected_commit:
            blockers.append(f"observation_commit_mismatch:{check_id}")
        status = observation.get("status")
        if status != "success":
            if isinstance(status, str) and status in NON_SUCCESS:
                blockers.append(f"check_{status}:{check_id}")
            else:
                blockers.append(f"check_invalid_status:{check_id}")
        if observation.get("redacted") is not True:
            blockers.append(f"evidence_not_redacted:{check_id}")
        observed_at = _parse_time(observation.get("observed_at"))
        if observed_at is None:
            blockers.append(f"invalid_observed_at:{check_id}")
        elif observed_at > instant:
            blockers.append(f"future_observation:{check_id}")
        fresh_until = _parse_time(observation.get("fresh_until"))
        if fresh_until is None:
            blockers.append(f"missing_or_invalid_fresh_until:{check_id}")
        elif fresh_until <= instant:
            blockers.append(f"stale_evidence:{check_id}")
        if observed_at is not None and fresh_until is not None and fresh_until <= observed_at:
            blockers.append(f"invalid_freshness_window:{check_id}")
        source = observation.get("source")
        if not isinstance(source, str) or not source.startswith("https://"):
            blockers.append(f"invalid_evidence_source:{check_id}")
        for field, expected in (
            ("target", expected_target),
            ("environment", expected_environment),
            ("policy_revision", expected_policy_revision),
        ):
            if expected is not None and observation.get(field) != expected:
                blockers.append(f"observation_{field}_mismatch:{check_id}")

    return {
        "readiness": "ready" if not blockers else "blocked",
        "blockers": sorted(set(blockers)),
        "expected_commit": expected_commit,
        "protected_action_permitted": False,
        "authorization_authority": "global-authorization-gate-1011",
    }
