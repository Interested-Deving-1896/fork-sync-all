"""Provider-neutral phase contract validation and transition policy.

This module is deliberately pure and offline. It does not authorize, schedule,
dispatch, persist, retry, checkpoint, restore, or call provider APIs.
"""
from __future__ import annotations

from datetime import datetime
import json
from typing import Any, Mapping

SCHEMA_VERSION = "1.0"
CONTRACT_REQUIRED = {
    "kind", "schema_version", "phase_id", "owner", "scope", "sequence",
    "depends_on", "entry_conditions", "exit_conditions",
    "capability_requirements", "authorization_policy_ref", "timeout_seconds",
    "retry_policy", "concurrency", "evidence_requirements",
    "human_review_required",
}
CONTRACT_OPTIONAL = {
    "operation_plan_digest", "checkpoint_ref", "recovery_guidance",
}
RECORD_REQUIRED = {
    "kind", "schema_version", "run_id", "phase_id", "plan_revision", "state",
    "attempt", "entry_conditions_met", "exit_conditions_met",
    "evidence_complete", "updated_at",
}
RECORD_OPTIONAL = {
    "authorization_decision_ref", "result_ref", "failure_ref",
    "blocked_reason", "skip_reason",
}
STATES = {
    "pending", "blocked", "running", "partial", "suspended",
    "failed", "skipped", "completed",
}
TRANSITIONS = {
    "pending": {"blocked", "skipped", "running"},
    "blocked": {"pending", "skipped", "running", "failed"},
    "running": {"blocked", "partial", "suspended", "failed", "completed"},
    "partial": {"blocked", "suspended", "failed", "running"},
    "suspended": {"blocked", "failed", "running"},
    "failed": {"running"},
    "skipped": set(),
    "completed": set(),
}


class PhaseModelError(ValueError):
    """Raised when a phase contract, record, or transition is invalid."""


def _require_string(value: Any, name: str) -> None:
    if not isinstance(value, str) or not value.strip():
        raise PhaseModelError(f"{name} must be a non-empty string")


def _require_string_list(value: Any, name: str) -> None:
    if not isinstance(value, list) or any(not isinstance(item, str) or not item.strip() for item in value):
        raise PhaseModelError(f"{name} must be an array of non-empty strings")
    if len(value) != len(set(value)):
        raise PhaseModelError(f"{name} must not contain duplicates")


def _require_bool(value: Any, name: str) -> None:
    if not isinstance(value, bool):
        raise PhaseModelError(f"{name} must be a boolean")


def _require_timestamp(value: Any, name: str) -> None:
    _require_string(value, name)
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise PhaseModelError(f"{name} must be an ISO-8601 timestamp") from exc
    if parsed.tzinfo is None:
        raise PhaseModelError(f"{name} must include a timezone")


def _keys(payload: Mapping[str, Any], required: set[str], optional: set[str], kind: str) -> None:
    missing = sorted(required - set(payload))
    unknown = sorted(set(payload) - required - optional)
    if missing:
        raise PhaseModelError(f"{kind} missing fields: {', '.join(missing)}")
    if unknown:
        raise PhaseModelError(f"{kind} has unknown fields: {', '.join(unknown)}")


def validate_phase_contract(payload: Mapping[str, Any]) -> dict[str, Any]:
    """Validate one declarative phase definition without granting authority."""
    if not isinstance(payload, Mapping):
        raise PhaseModelError("phase contract must be an object")
    _keys(payload, CONTRACT_REQUIRED, CONTRACT_OPTIONAL, "phase contract")
    if payload["kind"] != "phase-contract" or payload["schema_version"] != SCHEMA_VERSION:
        raise PhaseModelError("unsupported phase contract kind or schema version")
    for name in ("phase_id", "authorization_policy_ref"):
        _require_string(payload[name], name)
    owner = payload["owner"]
    if not isinstance(owner, Mapping) or set(owner) != {"engine", "issue"}:
        raise PhaseModelError("owner must contain exactly engine and issue")
    _require_string(owner["engine"], "owner.engine")
    _require_string(owner["issue"], "owner.issue")
    if not owner["issue"].startswith("#") or not owner["issue"][1:].isdigit() or owner["issue"] == "#0":
        raise PhaseModelError("owner.issue must be a positive GitHub issue reference")
    scope = payload["scope"]
    if not isinstance(scope, Mapping) or set(scope) != {"kind", "id"}:
        raise PhaseModelError("scope must contain exactly kind and id")
    _require_string(scope["kind"], "scope.kind")
    _require_string(scope["id"], "scope.id")
    if isinstance(payload["sequence"], bool) or not isinstance(payload["sequence"], int) or payload["sequence"] < 0:
        raise PhaseModelError("sequence must be a non-negative integer")
    for name in ("depends_on", "entry_conditions", "exit_conditions", "capability_requirements", "evidence_requirements"):
        _require_string_list(payload[name], name)
    if payload["phase_id"] in payload["depends_on"]:
        raise PhaseModelError("a phase cannot depend on itself")
    if isinstance(payload["timeout_seconds"], bool) or not isinstance(payload["timeout_seconds"], int) or payload["timeout_seconds"] < 1:
        raise PhaseModelError("timeout_seconds must be a positive integer")
    retry = payload["retry_policy"]
    if not isinstance(retry, Mapping) or set(retry) != {"max_attempts", "retry_on", "backoff_seconds"}:
        raise PhaseModelError("retry_policy has an invalid shape")
    if isinstance(retry["max_attempts"], bool) or not isinstance(retry["max_attempts"], int) or retry["max_attempts"] < 1:
        raise PhaseModelError("retry_policy.max_attempts must be at least 1")
    _require_string_list(retry["retry_on"], "retry_policy.retry_on")
    if isinstance(retry["backoff_seconds"], bool) or not isinstance(retry["backoff_seconds"], int) or retry["backoff_seconds"] < 0:
        raise PhaseModelError("retry_policy.backoff_seconds must be non-negative")
    concurrency = payload["concurrency"]
    if not isinstance(concurrency, Mapping) or set(concurrency) != {"mode", "key"}:
        raise PhaseModelError("concurrency must contain exactly mode and key")
    if concurrency["mode"] not in {"serial", "parallel"}:
        raise PhaseModelError("concurrency.mode must be serial or parallel")
    _require_string(concurrency["key"], "concurrency.key")
    _require_bool(payload["human_review_required"], "human_review_required")
    if "operation_plan_digest" in payload:
        digest = payload["operation_plan_digest"]
        if not isinstance(digest, str) or len(digest) != 64 or any(c not in "0123456789abcdef" for c in digest):
            raise PhaseModelError("operation_plan_digest must be a lowercase SHA-256 digest")
    for name in ("checkpoint_ref", "recovery_guidance"):
        if name in payload:
            _require_string(payload[name], name)
    return dict(payload)


def validate_execution_record(payload: Mapping[str, Any]) -> dict[str, Any]:
    """Validate a phase execution evidence record; no state is persisted."""
    if not isinstance(payload, Mapping):
        raise PhaseModelError("phase execution record must be an object")
    _keys(payload, RECORD_REQUIRED, RECORD_OPTIONAL, "phase execution record")
    if payload["kind"] != "phase-execution-record" or payload["schema_version"] != SCHEMA_VERSION:
        raise PhaseModelError("unsupported phase execution record kind or schema version")
    for name in ("run_id", "phase_id", "plan_revision"):
        _require_string(payload[name], name)
    if payload["state"] not in STATES:
        raise PhaseModelError("unknown phase state")
    if isinstance(payload["attempt"], bool) or not isinstance(payload["attempt"], int) or payload["attempt"] < 0:
        raise PhaseModelError("attempt must be a non-negative integer")
    for name in ("entry_conditions_met", "exit_conditions_met", "evidence_complete"):
        _require_bool(payload[name], name)
    _require_timestamp(payload["updated_at"], "updated_at")
    for name in RECORD_OPTIONAL:
        if name in payload:
            _require_string(payload[name], name)
    if payload["state"] == "completed" and not (
        payload["entry_conditions_met"] and payload["exit_conditions_met"] and payload["evidence_complete"] and payload.get("result_ref")
    ):
        raise PhaseModelError("completed requires met entry/exit conditions, complete evidence, and result_ref")
    if payload["state"] == "running" and not (
        payload["entry_conditions_met"] and payload.get("authorization_decision_ref")
    ):
        raise PhaseModelError("running requires met entry conditions and an authorization decision reference")
    if payload["state"] == "blocked" and not payload.get("blocked_reason"):
        raise PhaseModelError("blocked requires blocked_reason")
    if payload["state"] == "skipped" and not payload.get("skip_reason"):
        raise PhaseModelError("skipped requires skip_reason")
    if payload["state"] == "failed" and not payload.get("failure_ref"):
        raise PhaseModelError("failed requires failure_ref")
    return dict(payload)


def validate_transition(
    from_state: str,
    to_state: str,
    *,
    entry_conditions_met: bool,
    exit_conditions_met: bool,
    evidence_complete: bool,
    authorization_decision_ref: str | None = None,
    result_ref: str | None = None,
    blocked_reason: str | None = None,
    skip_reason: str | None = None,
    failure_ref: str | None = None,
    attempt: int = 0,
    max_attempts: int = 1,
    retry_approval_ref: str | None = None,
) -> dict[str, Any]:
    """Validate one proposed transition; it never performs that transition.

    Authorization is represented only by a reference to an external decision.
    This function does not interpret the decision or confer permission.
    """
    if from_state not in STATES or to_state not in STATES:
        raise PhaseModelError("unknown phase state")
    if to_state not in TRANSITIONS[from_state]:
        raise PhaseModelError(f"transition {from_state} -> {to_state} is not allowed")
    if to_state == "running":
        if not entry_conditions_met:
            raise PhaseModelError("running requires all entry conditions to be met")
        _require_string(authorization_decision_ref, "authorization_decision_ref")
    if to_state == "completed":
        if not (entry_conditions_met and exit_conditions_met and evidence_complete):
            raise PhaseModelError("completion requires entry/exit conditions and complete evidence")
        _require_string(result_ref, "result_ref")
    if to_state == "blocked":
        _require_string(blocked_reason, "blocked_reason")
    if to_state == "skipped":
        _require_string(skip_reason, "skip_reason")
    if to_state == "failed":
        _require_string(failure_ref, "failure_ref")
    if from_state == "failed" and to_state == "running":
        if isinstance(attempt, bool) or not isinstance(attempt, int) or attempt < 1 or attempt >= max_attempts:
            raise PhaseModelError("retry attempt is outside the declared attempt budget")
        _require_string(retry_approval_ref, "retry_approval_ref")
    return {
        "from_state": from_state,
        "to_state": to_state,
        "authorization_decision_ref": authorization_decision_ref,
        "evidence_complete": evidence_complete,
    }


def parse_phase_document(raw: str) -> dict[str, Any]:
    """Parse strict JSON and validate either a phase contract or execution record."""
    def unique_pairs(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
        result: dict[str, Any] = {}
        for key, value in pairs:
            if key in result:
                raise PhaseModelError(f"duplicate JSON key: {key}")
            result[key] = value
        return result
    try:
        payload = json.loads(raw, object_pairs_hook=unique_pairs)
    except (json.JSONDecodeError, TypeError) as exc:
        raise PhaseModelError(f"invalid phase JSON: {exc}") from exc
    if not isinstance(payload, dict):
        raise PhaseModelError("phase JSON must contain an object")
    if payload.get("kind") == "phase-contract":
        return validate_phase_contract(payload)
    if payload.get("kind") == "phase-execution-record":
        return validate_execution_record(payload)
    raise PhaseModelError("kind must be phase-contract or phase-execution-record")
