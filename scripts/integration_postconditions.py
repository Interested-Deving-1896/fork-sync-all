"""Offline, deterministic evaluator for revision-pinned integration postconditions.

This module consumes a captured envelope only. It performs no network access,
provider writes, workflow dispatch, authorization, retries, or remediation.
"""
from __future__ import annotations

import re
from datetime import datetime, timezone
from typing import Any, Mapping

_SHA256 = re.compile(r"^[a-fA-F0-9]{64}$")


def _is_nonempty(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _parse_time(value: Any) -> datetime | None:
    if not isinstance(value, str):
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        return None
    return parsed.astimezone(timezone.utc)


def _valid_revision_map(value: Any) -> bool:
    return (isinstance(value, dict) and bool(value)
            and all(_is_nonempty(k) and _is_nonempty(v) for k, v in value.items()))


def validate_envelope(record: Mapping[str, Any]) -> list[str]:
    """Return structural errors without attempting to infer missing fields."""
    errors: list[str] = []
    if record.get("schema_version") != "1.0":
        errors.append("schema_version must be '1.0'")
    plan = record.get("plan")
    if not isinstance(plan, dict):
        errors.append("plan must be an object")
        plan = {}
    for field in ("provider", "instance", "target_id", "operation_id"):
        if not _is_nonempty(plan.get(field)):
            errors.append(f"plan.{field} must be a non-empty string")
    if not _is_nonempty(plan.get("plan_digest")) or not _SHA256.fullmatch(str(plan.get("plan_digest", ""))):
        errors.append("plan.plan_digest must be a SHA-256 hex digest")
    if not _valid_revision_map(plan.get("component_revisions")):
        errors.append("plan.component_revisions must be a non-empty component-to-revision map")
    required = record.get("required_postconditions")
    if not isinstance(required, list) or not required:
        errors.append("required_postconditions must be a non-empty array")
    elif any(not isinstance(item, dict) or not _is_nonempty(item.get("id"))
             or not _is_nonempty(item.get("expected_state")) for item in required):
        errors.append("each required postcondition needs non-empty id and expected_state")
    elif len({item["id"] for item in required}) != len(required):
        errors.append("required_postconditions IDs must be unique")
    observations = record.get("observations")
    if not isinstance(observations, list):
        errors.append("observations must be an array")
    elif any(not isinstance(item, dict) or not _is_nonempty(item.get("postcondition_id"))
             for item in observations):
        errors.append("each observation needs a non-empty postcondition_id")
    return errors


def _classify_one(requirement: Mapping[str, Any], observations: list[Mapping[str, Any]],
                  plan: Mapping[str, Any], now: datetime, max_age_seconds: int) -> dict[str, Any]:
    pid = requirement["id"]
    applicability = requirement.get("applicability")
    if applicability is not None:
        required_rule_fields = ("rule_id", "rule_version", "owner", "rationale")
        if (not isinstance(applicability, dict)
                or applicability.get("status") != "not_applicable"
                or any(not _is_nonempty(applicability.get(field)) for field in required_rule_fields)):
            return {"postcondition_id": pid, "outcome": "unverifiable",
                    "reason": "not_applicable requires a versioned rule ID, rule version, owner, and rationale.",
                    "evidence_id": None}
        return {"postcondition_id": pid, "outcome": "not_applicable",
                "reason": "A declared owner-approved applicability rule excludes this postcondition.",
                "evidence_id": None}
    matches = [item for item in observations if item.get("postcondition_id") == pid]
    if not matches:
        return {"postcondition_id": pid, "outcome": "unverifiable",
                "reason": "No observation was supplied for this required postcondition.", "evidence_id": None}
    if len(matches) != 1:
        return {"postcondition_id": pid, "outcome": "ambiguous",
                "reason": "Multiple observations were supplied for the same postcondition.", "evidence_id": None}
    obs = matches[0]
    evidence_id = obs.get("evidence_id") if _is_nonempty(obs.get("evidence_id")) else None

    identity_fields = ("provider", "instance", "target_id", "operation_id", "plan_digest")
    for field in identity_fields:
        if obs.get(field) != plan.get(field):
            return {"postcondition_id": pid, "outcome": "ambiguous",
                    "reason": f"Observation {field} does not match the immutable plan identity.", "evidence_id": evidence_id}
    if obs.get("component_revisions") != plan.get("component_revisions"):
        return {"postcondition_id": pid, "outcome": "ambiguous",
                "reason": "Observed component revisions do not exactly match the plan revisions.", "evidence_id": evidence_id}
    special = obs.get("collection_status")
    if special in {"inaccessible", "unsupported"}:
        return {"postcondition_id": pid, "outcome": special,
                "reason": f"Read-only observation reports {special}.", "evidence_id": evidence_id}

    stamp = _parse_time(obs.get("observed_at"))
    if stamp is None:
        return {"postcondition_id": pid, "outcome": "unverifiable",
                "reason": "Observation timestamp is missing, invalid, or lacks a timezone.", "evidence_id": evidence_id}
    age = (now - stamp).total_seconds()
    if age < -300:
        return {"postcondition_id": pid, "outcome": "ambiguous",
                "reason": "Observation timestamp is materially in the future.", "evidence_id": evidence_id}
    if age > max_age_seconds:
        return {"postcondition_id": pid, "outcome": "stale",
                "reason": "Observation exceeds the configured freshness window.", "evidence_id": evidence_id}
    if obs.get("coverage_complete") is not True or obs.get("pagination_complete") is not True:
        return {"postcondition_id": pid, "outcome": "partial",
                "reason": "Observation coverage or pagination is incomplete.", "evidence_id": evidence_id}
    if obs.get("collector_read_only") is not True or obs.get("collector_independent") is not True:
        return {"postcondition_id": pid, "outcome": "unverifiable",
                "reason": "A distinct read-only observation path is required for independent verification.", "evidence_id": evidence_id}
    if not _is_nonempty(obs.get("collector_id")) or not _is_nonempty(obs.get("collector_version")):
        return {"postcondition_id": pid, "outcome": "unverifiable",
                "reason": "Collector identity and version are required.", "evidence_id": evidence_id}
    if not evidence_id or not _SHA256.fullmatch(str(obs.get("evidence_digest", ""))):
        return {"postcondition_id": pid, "outcome": "unverifiable",
                "reason": "A stable evidence ID and SHA-256 digest are required.", "evidence_id": evidence_id}
    if not _is_nonempty(obs.get("observed_state")):
        return {"postcondition_id": pid, "outcome": "unverifiable",
                "reason": "Observed state is absent.", "evidence_id": evidence_id}
    if obs.get("observed_state") != requirement.get("expected_state"):
        return {"postcondition_id": pid, "outcome": "failed",
                "reason": "Observed state does not satisfy the required postcondition.", "evidence_id": evidence_id}
    return {"postcondition_id": pid, "outcome": "verified",
            "reason": "Exact target, operation, plan, revisions, freshness, coverage and independent evidence match.",
            "evidence_id": evidence_id}


def evaluate(record: Mapping[str, Any], *, now: datetime | None = None,
             max_age_seconds: int = 3600) -> dict[str, Any]:
    """Evaluate every required postcondition; malformed input is unverifiable."""
    errors = validate_envelope(record)
    if errors:
        return {"schema_version": "1.0", "outcome": "unverifiable", "results": [],
                "limitations": errors, "verified_count": 0, "required_count": 0}
    if not isinstance(max_age_seconds, int) or max_age_seconds < 0:
        raise ValueError("max_age_seconds must be a non-negative integer")
    now = now or datetime.now(timezone.utc)
    if now.tzinfo is None:
        raise ValueError("now must be timezone-aware")
    plan = record["plan"]
    results = [_classify_one(req, record["observations"], plan, now, max_age_seconds)
               for req in record["required_postconditions"]]
    outcomes = {item["outcome"] for item in results}
    if outcomes == {"not_applicable"}:
        overall = "not_applicable"
    elif outcomes.issubset({"verified", "not_applicable"}):
        overall = "verified"
    elif "ambiguous" in outcomes:
        overall = "ambiguous"
    elif "stale" in outcomes:
        overall = "stale"
    elif "inaccessible" in outcomes:
        overall = "inaccessible"
    elif "unsupported" in outcomes:
        overall = "unsupported"
    elif "unverifiable" in outcomes:
        overall = "unverifiable"
    elif "partial" in outcomes:
        overall = "partial"
    elif "failed" in outcomes:
        overall = "failed"
    else:
        overall = "unverifiable"
    return {
        "schema_version": "1.0",
        "outcome": overall,
        "results": results,
        "limitations": [],
        "verified_count": sum(item["outcome"] == "verified" for item in results),
        "required_count": len(results),
    }
