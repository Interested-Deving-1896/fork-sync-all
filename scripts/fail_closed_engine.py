"""Deterministic fail-closed admission decisions; no permissions or mutations are granted."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any


def _parse_time(value: Any) -> datetime | None:
    if not isinstance(value, str) or not value.strip():
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        return None
    return parsed.astimezone(timezone.utc)


def evaluate_transition(policy: dict[str, Any], evidence: dict[str, Any], *, now: datetime | None = None) -> dict[str, Any]:
    """Evaluate explicit policy/evidence. Missing or uncertain evidence never allows.

    policy: {policy_id, authorized: bool, required_evidence: [keys], max_evidence_age_seconds: positive integer}
    evidence[key]: {status: "satisfied"|"failed"|"unknown", observed_at: ISO8601, expires_at?: ISO8601}
    The function is pure and does not interpret provenance as authorization.
    """
    reasons: list[dict[str, str]] = []
    if not isinstance(policy, dict) or not isinstance(evidence, dict):
        return {"decision": "indeterminate", "policy_id": None, "reasons": [{"code": "invalid_input", "detail": "Policy and evidence must be mappings."}]}
    policy_id = policy.get("policy_id") if isinstance(policy.get("policy_id"), str) else None
    required = policy.get("required_evidence")
    max_age = policy.get("max_evidence_age_seconds")
    if (not policy_id or not isinstance(required, list)
            or any(not isinstance(x, str) or not x for x in required)
            or not isinstance(max_age, int) or isinstance(max_age, bool) or max_age <= 0):
        return {"decision": "indeterminate", "policy_id": policy_id, "reasons": [{"code": "invalid_policy", "detail": "policy_id, required_evidence, and positive max_evidence_age_seconds are required."}]}
    if policy.get("authorized") is False:
        reasons.append({"code": "not_authorized", "detail": "The caller did not authorize this transition."})
    elif policy.get("authorized") is not True:
        reasons.append({"code": "authorization_unknown", "detail": "Explicit authorization evidence is missing."})
    if len(set(required)) != len(required):
        reasons.append({"code": "duplicate_requirement", "detail": "required_evidence contains duplicate keys."})
    instant = now or datetime.now(timezone.utc)
    if not isinstance(instant, datetime) or instant.tzinfo is None:
        reasons.append({"code": "invalid_clock", "detail": "Evaluation time must be a timezone-aware datetime."})
    else:
        instant = instant.astimezone(timezone.utc)
        for key in sorted(set(required)):
            item = evidence.get(key)
            if not isinstance(item, dict):
                reasons.append({"code": "evidence_missing", "detail": f"Required evidence '{key}' is missing."})
                continue
            status = item.get("status")
            if status == "failed":
                reasons.append({"code": "evidence_failed", "detail": f"Required evidence '{key}' explicitly failed."})
                continue
            if status != "satisfied":
                reasons.append({"code": "evidence_unknown", "detail": f"Required evidence '{key}' is not satisfied."})
                continue
            observed = _parse_time(item.get("observed_at"))
            if observed is None:
                reasons.append({"code": "evidence_timestamp_invalid", "detail": f"Evidence '{key}' has no valid timezone-aware observed_at."})
                continue
            if observed > instant:
                reasons.append({"code": "evidence_from_future", "detail": f"Evidence '{key}' is newer than the evaluation clock."})
                continue
            if (instant - observed).total_seconds() > max_age:
                reasons.append({"code": "evidence_stale", "detail": f"Evidence '{key}' exceeds the policy freshness window."})
                continue
            expires = item.get("expires_at")
            if expires is not None:
                expiry = _parse_time(expires)
                if expiry is None or expiry <= instant:
                    reasons.append({"code": "evidence_stale", "detail": f"Evidence '{key}' is expired or has an invalid expiry."})
    hard_denials = {"not_authorized", "evidence_failed"}
    decision = "deny" if any(r["code"] in hard_denials for r in reasons) else ("indeterminate" if reasons else "allow")
    return {"decision": decision, "policy_id": policy_id, "reasons": reasons}
