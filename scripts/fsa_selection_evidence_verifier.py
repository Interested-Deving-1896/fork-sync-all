"""Offline verifier for authenticated source-selection evidence.

Trust and replay implementations are injected. This module performs no network
requests, loads no keys, and never grants authorization or performs writes.
"""
from __future__ import annotations
import hashlib
import json
from datetime import datetime, timezone
from typing import Any, Callable, Mapping, Protocol

class ReplayStore(Protocol):
    def claim(self, issuer: str, evidence_id: str, audience: str, expires_at: str) -> bool:
        """Atomically claim a one-time evidence identity; False means replay."""

def canonical_json(value: Any) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False,
                      allow_nan=False).encode("utf-8")

def _timestamp(value: Any, field: str) -> datetime:
    if not isinstance(value, str) or not value.endswith("Z"):
        raise ValueError(f"{field}: UTC RFC3339 timestamp ending in Z required")
    try:
        parsed = datetime.fromisoformat(value[:-1] + "+00:00")
    except ValueError as exc:
        raise ValueError(f"{field}: invalid timestamp") from exc
    return parsed.astimezone(timezone.utc)

def _required_text(value: Any, field: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field}: non-empty string required")
    return value

def verify_selection_evidence(envelope: Mapping[str, Any], expected: Mapping[str, Any],
                              authenticate: Callable[[str, str, bytes, str], bool],
                              replay_store: ReplayStore, *, now: datetime | None = None,
                              max_age_seconds: int = 900) -> dict[str, Any]:
    """Authenticate and bind signed inventory. Trust and replay are injected."""
    if not isinstance(envelope, Mapping) or set(envelope) != {"payload", "signature"}:
        raise ValueError("ENVELOPE_SHAPE_INVALID")
    payload, signature = envelope["payload"], envelope["signature"]
    if not isinstance(payload, Mapping) or not isinstance(signature, Mapping):
        raise ValueError("ENVELOPE_SHAPE_INVALID")
    required = {"schema_version", "issuer", "evidence_id", "policy_bundle_revision",
                "source", "selection", "audience", "correlation_id", "issued_at",
                "expires_at", "payload_digest"}
    if set(payload) != required:
        raise ValueError("PAYLOAD_FIELDS_INVALID")
    if payload.get("schema_version") != "1.0":
        raise ValueError("SCHEMA_VERSION_UNSUPPORTED")
    issuer = _required_text(payload.get("issuer"), "issuer")
    evidence_id = _required_text(payload.get("evidence_id"), "evidence_id")
    audience = _required_text(payload.get("audience"), "audience")
    correlation = _required_text(payload.get("correlation_id"), "correlation_id")
    source, selection = payload.get("source"), payload.get("selection")
    if not isinstance(source, Mapping) or not isinstance(selection, Mapping):
        raise ValueError("SOURCE_OR_SELECTION_INVALID")
    source_fields = {"provider", "host", "repository", "ref", "sha"}
    selection_fields = {"query", "scope", "pagination_complete", "inventory_complete", "item_ids"}
    if set(source) != source_fields or set(selection) != selection_fields:
        raise ValueError("SOURCE_OR_SELECTION_FIELDS_INVALID")
    for field in source_fields:
        _required_text(source.get(field), "source." + field)
    for field in ("query", "scope"):
        _required_text(selection.get(field), "selection." + field)
    items = selection.get("item_ids")
    if not isinstance(items, list) or any(not isinstance(x, str) or not x for x in items):
        raise ValueError("SELECTED_ITEMS_INVALID")
    if len(items) != len(set(items)):
        raise ValueError("SELECTED_ITEMS_INVALID")
    if selection.get("pagination_complete") is not True or selection.get("inventory_complete") is not True:
        raise ValueError("INVENTORY_INCOMPLETE")
    if not items:
        raise ValueError("SELECTED_ITEMS_EMPTY")
    if not isinstance(expected, Mapping):
        raise ValueError("EXPECTED_BINDING_INVALID")
    for field in ("policy_bundle_revision", "source", "selection", "audience", "correlation_id"):
        if field not in expected or payload.get(field) != expected[field]:
            raise ValueError("EVIDENCE_BINDING_MISMATCH")
    unsigned = dict(payload)
    supplied_digest = unsigned.pop("payload_digest")
    calculated = hashlib.sha256(canonical_json(unsigned)).hexdigest()
    if not isinstance(supplied_digest, str) or supplied_digest != calculated:
        raise ValueError("PAYLOAD_DIGEST_MISMATCH")
    if set(signature) != {"algorithm", "key_id", "value"}:
        raise ValueError("SIGNATURE_METADATA_INVALID")
    algorithm = _required_text(signature.get("algorithm"), "signature.algorithm")
    key_id = _required_text(signature.get("key_id"), "signature.key_id")
    value = _required_text(signature.get("value"), "signature.value")
    if algorithm != "Ed25519":
        raise ValueError("SIGNATURE_ALGORITHM_UNSUPPORTED")
    try:
        authenticated = authenticate(issuer, key_id, canonical_json(payload), value)
    except Exception as exc:
        raise ValueError("AUTHENTICATOR_UNAVAILABLE") from exc
    if authenticated is not True:
        raise ValueError("SIGNATURE_UNTRUSTED")
    current = now or datetime.now(timezone.utc)
    if current.tzinfo is None or current.utcoffset() is None:
        raise ValueError("VERIFIER_CLOCK_INVALID")
    current = current.astimezone(timezone.utc)
    issued = _timestamp(payload.get("issued_at"), "issued_at")
    expires = _timestamp(payload.get("expires_at"), "expires_at")
    if issued > current:
        raise ValueError("EVIDENCE_FUTURE_DATED")
    if expires <= current or expires <= issued:
        raise ValueError("EVIDENCE_EXPIRED_OR_INVALID")
    if (current - issued).total_seconds() > max_age_seconds:
        raise ValueError("EVIDENCE_STALE")
    try:
        claimed = replay_store.claim(issuer, evidence_id, audience, payload["expires_at"])
    except Exception as exc:
        raise ValueError("REPLAY_STORE_UNAVAILABLE") from exc
    if claimed is not True:
        raise ValueError("EVIDENCE_REPLAYED")
    return {"verification": "verified", "evidence_id": evidence_id, "issuer": issuer,
            "audience": audience, "correlation_id": correlation, "source": dict(source),
            "selection": dict(selection), "policy_bundle_revision": payload["policy_bundle_revision"],
            "payload_digest": supplied_digest, "verified_at": current.isoformat().replace("+00:00", "Z"),
            "verifier": "fsa-selection-evidence-verifier/v1"}
