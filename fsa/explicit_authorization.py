"""Offline request/evidence client for the sole FSA authorization authority.

This module never makes grant/deny decisions, accesses credentials, contacts
providers, dispatches work, or invokes mutation writers. A verifier is injected
by the caller and must independently validate opaque evidence from #1011.
"""
from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from typing import Any, Callable

AUTHORITY = "fsa-global-authorization-gate-1011"
REQUIRED_BINDINGS = (
    "request_id", "operation_id", "target", "operation", "ref",
    "inputs_sha256", "plan_sha256", "mutation_class",
    "credential_class", "preconditions_sha256", "expires_at",
)


def canonical_digest(value: Any) -> str:
    """Return a stable SHA-256 over JSON-compatible data."""
    encoded = json.dumps(value, sort_keys=True, separators=(",", ":"),
                         ensure_ascii=False, allow_nan=False).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def normalize_request(request: dict[str, Any]) -> dict[str, Any]:
    """Validate and normalize an exact authorization request; does not authorize."""
    if not isinstance(request, dict):
        raise ValueError("request must be an object")
    if request.get("schema_version") != "1.0":
        raise ValueError("unsupported schema_version")
    if request.get("authority") != AUTHORITY:
        raise ValueError("request must name the canonical #1011 authority")
    missing = [key for key in REQUIRED_BINDINGS
               if not isinstance(request.get(key), str) or not request[key].strip()]
    if missing:
        raise ValueError("missing or empty exact bindings: " + ", ".join(missing))
    for key in ("inputs_sha256", "plan_sha256", "preconditions_sha256"):
        value = request[key]
        if len(value) != 64 or any(ch not in "0123456789abcdef" for ch in value):
            raise ValueError(f"{key} must be a lowercase SHA-256 digest")
    try:
        expiry = datetime.fromisoformat(request["expires_at"].replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValueError("expires_at must be an ISO-8601 timestamp") from exc
    if expiry.tzinfo is None:
        raise ValueError("expires_at must include a timezone")
    if not isinstance(request.get("scope"), dict) or not request["scope"]:
        raise ValueError("scope must be a non-empty exact-scope object")
    normalized = dict(request)
    normalized["scope"] = dict(sorted(request["scope"].items()))
    return normalized


def prepare_request(request: dict[str, Any]) -> dict[str, Any]:
    """Return a canonical request envelope and digest, never a grant."""
    normalized = normalize_request(request)
    return {
        "status": "prepared",
        "authority": AUTHORITY,
        "request": normalized,
        "request_sha256": canonical_digest(normalized),
        "authorization_decision": "not_evaluated",
        "permission_granted": False,
        "writer_allowed": False,
        "side_effects": "none",
    }


def validate_decision_reference(
    prepared: dict[str, Any],
    reference: dict[str, Any] | None,
    verifier: Callable[[dict[str, Any], str], bool] | None,
    *,
    now: datetime | None = None,
) -> dict[str, Any]:
    """Validate binding and ask an injected verifier to check external #1011 evidence.

    The verifier is responsible for authenticity, revocation, one-time/replay
    status and authority-side state. This function does not validate signatures.
    Even a verified reference is evidence only; writers must re-check #1011.
    """
    if not isinstance(prepared, dict) or prepared.get("authority") != AUTHORITY:
        return _blocked("prepared request is invalid")
    request = prepared.get("request")
    digest = prepared.get("request_sha256")
    try:
        normalized = normalize_request(request)
    except (TypeError, ValueError):
        return _blocked("prepared request bindings are invalid")
    if not isinstance(digest, str) or canonical_digest(normalized) != digest:
        return _blocked("prepared request digest mismatch")
    if not isinstance(reference, dict):
        return _blocked("decision reference is missing")
    if verifier is None:
        return _blocked("no authoritative evidence verifier is available")
    expected = {
        "authority": AUTHORITY,
        "request_sha256": digest,
        "request_id": request["request_id"],
        "operation_id": request["operation_id"],
        "target": request["target"],
        "operation": request["operation"],
        "ref": request["ref"],
        "plan_sha256": request["plan_sha256"],
        "mutation_class": request["mutation_class"],
        "credential_class": request["credential_class"],
        "preconditions_sha256": request["preconditions_sha256"],
        "scope": request["scope"],
    }
    for key, value in expected.items():
        if reference.get(key) != value:
            return _blocked("decision reference binding mismatch: " + key)
    if reference.get("status") != "approved":
        return _blocked("decision reference is not approved by #1011")
    if not isinstance(reference.get("decision_id"), str) or not reference["decision_id"].strip():
        return _blocked("opaque decision_id is missing")
    expires = reference.get("expires_at")
    if not isinstance(expires, str):
        return _blocked("decision reference expiry is missing")
    try:
        reference_expiry = datetime.fromisoformat(expires.replace("Z", "+00:00"))
    except ValueError:
        return _blocked("decision reference expiry is invalid")
    if reference_expiry.tzinfo is None:
        return _blocked("decision reference expiry lacks timezone")
    current = now or datetime.now(timezone.utc)
    request_expiry = datetime.fromisoformat(request["expires_at"].replace("Z", "+00:00"))
    if current.tzinfo is None or reference_expiry <= current or request_expiry <= current:
        return _blocked("request or decision reference is expired, or current time is invalid")
    if reference_expiry > request_expiry:
        return _blocked("decision reference outlives the requested authorization window")
    try:
        verified = verifier(reference, digest) is True
    except Exception:
        verified = False
    if not verified:
        return _blocked("authoritative evidence verification failed")
    return {
        "status": "evidence_verified",
        "authority": AUTHORITY,
        "decision_id": reference.get("decision_id"),
        "request_sha256": digest,
        "authorization_decision": "external_evidence_verified",
        "permission_granted": False,
        "writer_allowed": False,
        "writer_boundary_recheck_required": True,
        "side_effects": "none",
    }


def _blocked(reason: str) -> dict[str, Any]:
    return {
        "status": "blocked",
        "reason": reason,
        "authorization_decision": "not_evaluated",
        "permission_granted": False,
        "writer_allowed": False,
        "side_effects": "none",
    }
