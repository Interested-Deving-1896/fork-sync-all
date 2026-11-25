"""Strict, provider-neutral operation-plan envelope.

This module validates and fingerprints immutable plans. It deliberately does
not authorize, schedule, dispatch, persist, or verify provider operations.
Those responsibilities remain with the Self-Operation lifecycle, the global
authorization gate, the provider adapter, and the durable journal.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
import hashlib
import json
import re
from typing import Any, Mapping

SCHEMA_VERSION = "1.0"
_REQUIRED = {
    "schema_version", "operation_id", "correlation_id", "idempotency_key",
    "operation", "provider", "target", "revision", "preconditions",
    "postconditions", "evidence_requirements", "created_at",
}
_ALLOWED = _REQUIRED | {"plan_digest"}
_SECRET_KEY = re.compile(r"(?:^|_)(?:token|secret|password|credential|private_key)(?:$|_)", re.I)


class EnvelopeError(ValueError):
    """Raised when an operation envelope is malformed or unsafe."""


@dataclass(frozen=True)
class OperationEnvelope:
    """Validated immutable JSON representation of one exact operation plan."""

    canonical_json: str
    plan_digest: str

    def as_dict(self) -> dict[str, Any]:
        return json.loads(self.canonical_json)


def _reject_secret_material(value: Any, path: str = "envelope") -> None:
    if isinstance(value, Mapping):
        for key, child in value.items():
            name = str(key)
            if _SECRET_KEY.search(name):
                raise EnvelopeError(f"secret-bearing field is forbidden: {path}.{name}")
            _reject_secret_material(child, f"{path}.{name}")
    elif isinstance(value, (list, tuple)):
        for index, child in enumerate(value):
            _reject_secret_material(child, f"{path}[{index}]")
    elif isinstance(value, str) and re.search(
        r"(?:gh[pousr]_[A-Za-z0-9]{20,}|glpat-[A-Za-z0-9_-]{20,})", value
    ):
        raise EnvelopeError(f"credential-like value is forbidden: {path}")


def _nonempty_string(value: Any, field: str) -> None:
    if not isinstance(value, str) or not value.strip():
        raise EnvelopeError(f"{field} must be a non-empty string")


def _string_list(value: Any, field: str) -> None:
    if not isinstance(value, list) or any(not isinstance(x, str) or not x.strip() for x in value):
        raise EnvelopeError(f"{field} must be an array of non-empty strings")


def _canonical(value: Mapping[str, Any]) -> str:
    try:
        return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    except (TypeError, ValueError) as exc:
        raise EnvelopeError(f"envelope is not JSON serializable: {exc}") from exc


def validate_envelope(payload: Mapping[str, Any]) -> OperationEnvelope:
    """Validate a plan envelope and return its canonical, digest-bound form.

    A supplied digest is checked, never trusted. Unknown keys and secret
    material are rejected so callers cannot silently widen the contract.
    """
    if not isinstance(payload, Mapping):
        raise EnvelopeError("envelope must be a JSON object")
    keys = set(payload)
    missing = sorted(_REQUIRED - keys)
    unknown = sorted(keys - _ALLOWED)
    if missing:
        raise EnvelopeError("missing required fields: " + ", ".join(missing))
    if unknown:
        raise EnvelopeError("unknown fields: " + ", ".join(map(str, unknown)))
    if payload["schema_version"] != SCHEMA_VERSION:
        raise EnvelopeError(f"unsupported schema_version: {payload['schema_version']!r}")

    for field in (
        "operation_id", "correlation_id", "idempotency_key", "operation",
        "provider", "revision", "created_at",
    ):
        _nonempty_string(payload[field], field)
    if not isinstance(payload["target"], Mapping) or not payload["target"]:
        raise EnvelopeError("target must be a non-empty object")
    for field in ("preconditions", "postconditions", "evidence_requirements"):
        _string_list(payload[field], field)

    try:
        timestamp = datetime.fromisoformat(payload["created_at"].replace("Z", "+00:00"))
        if timestamp.tzinfo is None:
            raise ValueError("timezone is required")
    except (TypeError, ValueError) as exc:
        raise EnvelopeError("created_at must be a timezone-aware ISO-8601 timestamp") from exc

    _reject_secret_material(payload)
    unsigned = {k: v for k, v in payload.items() if k != "plan_digest"}
    canonical_unsigned = _canonical(unsigned)
    digest = hashlib.sha256(canonical_unsigned.encode("utf-8")).hexdigest()
    supplied = payload.get("plan_digest")
    if supplied is not None and supplied != digest:
        raise EnvelopeError("plan_digest does not match the canonical plan")

    signed = dict(unsigned)
    signed["plan_digest"] = digest
    return OperationEnvelope(canonical_json=_canonical(signed), plan_digest=digest)


def _unique_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise EnvelopeError(f"duplicate JSON object key: {key}")
        result[key] = value
    return result


def parse_envelope(raw_json: str) -> OperationEnvelope:
    """Parse strict JSON; malformed, duplicate-key, or non-object input fails closed."""
    if not isinstance(raw_json, str) or not raw_json.strip():
        raise EnvelopeError("envelope JSON must be a non-empty string")
    try:
        payload = json.loads(raw_json, object_pairs_hook=_unique_object)
    except json.JSONDecodeError as exc:
        raise EnvelopeError(f"malformed envelope JSON: {exc.msg}") from exc
    if not isinstance(payload, dict):
        raise EnvelopeError("envelope JSON must contain an object")
    return validate_envelope(payload)
