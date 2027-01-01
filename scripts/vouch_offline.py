#!/usr/bin/env python3
"""Offline-only Vouch admission, Ed25519 decision verification, and plan generation.

This module has no network, filesystem-write, credential, Git, or provider adapter.
It never consumes a nonce or publishes a plan. Callers must supply a trusted-key
snapshot and an authoritative consumed-decision snapshot; production replay
reservation and publication remain separate, unimplemented protected services.
"""
from __future__ import annotations

import base64
import hashlib
import json
import re
import unicodedata
from datetime import datetime, timedelta, timezone
from typing import Any, Mapping, Sequence
from urllib.parse import urlsplit

from jsonschema import Draft202012Validator, FormatChecker

REPOSITORY = "Interested-Deving-1896/fork-sync-all"
REPOSITORY_ID = 1168744302
TARGET_REF = "refs/heads/main"
TARGET_PATH = "config/vouch-registry.yml"
OPERATION = "create_registry_pull_request"
MAX_EVIDENCE_AGE = timedelta(hours=24)
MAX_REQUEST_AGE = timedelta(days=7)
MAX_DECISION_AGE = timedelta(hours=24)
ALLOWED_PROVIDERS = {"github", "gitlab", "codeberg"}
ALLOWED_HOSTS = {"github.com", "gitlab.com", "codeberg.org"}
ALLOWED_METHODS = {"bio-marker", "repo-marker", "cross-link", "org-member"}
SHA256_RE = re.compile(r"^[a-f0-9]{64}$")
OBJECT_RE = re.compile(r"^(?:[a-f0-9]{40}|[a-f0-9]{64})$")


class AdmissionError(ValueError):
    """Raised when any offline admission or authorization invariant fails."""


def _pairs_no_duplicates(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise AdmissionError(f"duplicate JSON key: {key}")
        result[key] = value
    return result


def load_json_strict(raw: str | bytes) -> Any:
    """Parse JSON while rejecting duplicate keys and non-standard constants."""
    try:
        return json.loads(
            raw,
            object_pairs_hook=_pairs_no_duplicates,
            parse_constant=lambda value: (_ for _ in ()).throw(
                AdmissionError(f"invalid JSON constant: {value}")
            ),
        )
    except (json.JSONDecodeError, UnicodeDecodeError) as exc:
        raise AdmissionError("invalid JSON document") from exc


def _normalize(value: Any) -> Any:
    if isinstance(value, str):
        normalized = unicodedata.normalize("NFC", value)
        if any(ord(char) < 0x20 and char not in "\t\n\r" for char in normalized):
            raise AdmissionError("control character in string")
        if "\x7f" in normalized:
            raise AdmissionError("DEL control character in string")
        return normalized
    if isinstance(value, list):
        return [_normalize(item) for item in value]
    if isinstance(value, dict):
        if any(not isinstance(key, str) for key in value):
            raise AdmissionError("object keys must be strings")
        normalized: dict[str, Any] = {}
        for key, item in value.items():
            normalized_key = unicodedata.normalize("NFC", key)
            if normalized_key in normalized:
                raise AdmissionError("object keys collide after Unicode normalization")
            normalized[normalized_key] = _normalize(item)
        return normalized
    if value is None or isinstance(value, (bool, int, float)):
        if isinstance(value, float) and (value != value or abs(value) == float("inf")):
            raise AdmissionError("non-finite number")
        return value
    raise AdmissionError(f"unsupported JSON value: {type(value).__name__}")


def canonical_json(value: Any) -> bytes:
    """Canonical UTF-8 JSON: NFC strings, sorted keys, compact separators."""
    normalized = _normalize(value)
    return json.dumps(
        normalized, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False
    ).encode("utf-8")


def sha256_hex(value: Any) -> str:
    return hashlib.sha256(canonical_json(value)).hexdigest()


def _load_schema(name: str) -> dict[str, Any]:
    from pathlib import Path

    path = Path(__file__).resolve().parents[1] / "schemas" / name
    try:
        schema = load_json_strict(path.read_text(encoding="utf-8"))
    except OSError as exc:
        raise AdmissionError(f"cannot read trusted schema: {name}") from exc
    Draft202012Validator.check_schema(schema)
    return schema


def validate_schema(instance: Any, schema_name: str) -> None:
    schema = _load_schema(schema_name)
    validator = Draft202012Validator(schema, format_checker=FormatChecker())
    errors = sorted(validator.iter_errors(instance), key=lambda error: list(error.path))
    if errors:
        first = errors[0]
        location = ".".join(str(part) for part in first.absolute_path) or "<root>"
        raise AdmissionError(f"{schema_name} rejected {location}: {first.message}")


def _parse_time(value: str, field: str) -> datetime:
    if not isinstance(value, str):
        raise AdmissionError(f"{field} must be an ISO-8601 timestamp")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise AdmissionError(f"{field} must be an ISO-8601 timestamp") from exc
    if parsed.tzinfo is None:
        raise AdmissionError(f"{field} must include a timezone")
    return parsed.astimezone(timezone.utc)


def _safe_profile_url(value: str) -> str:
    if not isinstance(value, str):
        raise AdmissionError("profile URL must be a string")
    try:
        parts = urlsplit(value)
        host = (parts.hostname or "").lower()
        if (
            parts.scheme != "https"
            or host not in ALLOWED_HOSTS
            or parts.username is not None
            or parts.password is not None
            or parts.port not in (None, 443)
            or not parts.path.strip("/")
            or parts.query
            or parts.fragment
        ):
            raise AdmissionError("profile URL is outside the static HTTPS host/path allowlist")
    except ValueError as exc:
        raise AdmissionError("invalid profile URL") from exc
    return value


def validate_evidence(
    evidence: Mapping[str, Any], request: Mapping[str, Any], request_digest: str,
    now: datetime,
) -> tuple[list[str], str]:
    allowed = {"schema_version", "request_id", "request_sha256", "observed_at", "observations"}
    if set(evidence) != allowed or evidence.get("schema_version") != 1:
        raise AdmissionError("evidence envelope has unknown or missing fields")
    if evidence.get("request_id") != request["request_id"]:
        raise AdmissionError("evidence request ID mismatch")
    if evidence.get("request_sha256") != request_digest:
        raise AdmissionError("evidence request digest mismatch")
    observed = _parse_time(evidence.get("observed_at"), "evidence.observed_at")
    if observed > now or now - observed > MAX_EVIDENCE_AGE:
        raise AdmissionError("evidence is future-dated or stale")
    if len(canonical_json(evidence)) > 64 * 1024:
        raise AdmissionError("evidence envelope exceeds the 64 KiB canonical size limit")
    observations = evidence.get("observations")
    if not isinstance(observations, list) or not observations or len(observations) > 32:
        raise AdmissionError("evidence must contain between one and 32 observations")
    requester = request["requester"]
    verified_methods: set[str] = set()
    for item in observations:
        fields = {"provider", "subject", "method", "result", "observed_at", "source", "sha256"}
        if not isinstance(item, dict) or set(item) != fields:
            raise AdmissionError("evidence observation has unknown or missing fields")
        provider = item["provider"]
        subject = item["subject"]
        method = item["method"]
        result = item["result"]
        if not isinstance(provider, str) or provider not in ALLOWED_PROVIDERS:
            raise AdmissionError("unsupported evidence provider")
        if not isinstance(subject, str) or subject.casefold() != requester["handle"].casefold():
            raise AdmissionError("evidence subject does not match requester")
        if not isinstance(method, str) or method not in ALLOWED_METHODS or result != "verified":
            raise AdmissionError("evidence method/result is not an accepted verification")
        source = _safe_profile_url(item["source"])
        expected_hosts = {"github": "github.com", "gitlab": "gitlab.com", "codeberg": "codeberg.org"}
        if urlsplit(source).hostname != expected_hosts[provider]:
            raise AdmissionError("evidence source host does not match its provider")
        item_time = _parse_time(item["observed_at"], "evidence observation timestamp")
        if item_time > now or now - item_time > MAX_EVIDENCE_AGE or item_time > observed:
            raise AdmissionError("evidence observation is future-dated, stale, or after envelope time")
        if not isinstance(item["sha256"], str) or not SHA256_RE.fullmatch(item["sha256"]):
            raise AdmissionError("evidence observation digest must be lowercase SHA-256")
        verified_methods.add(item["method"])
    if not verified_methods:
        raise AdmissionError("no qualifying verification evidence")
    return sorted(verified_methods), sha256_hex(evidence)


def validate_and_plan(
    request: Mapping[str, Any],
    evidence: Mapping[str, Any],
    registry: Mapping[str, Any],
    expected_base_sha: str,
    *,
    now: datetime | None = None,
) -> dict[str, Any]:
    """Create a reproducible plan-only registry entry; never mutate any input."""
    now = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
    request = _normalize(dict(request))
    evidence = _normalize(dict(evidence))
    registry = _normalize(dict(registry))
    validate_schema(request, "vouch-intake-request.schema.json")
    received_at = _parse_time(request["received_at"], "request.received_at")
    if received_at > now or now - received_at > MAX_REQUEST_AGE:
        raise AdmissionError("request is future-dated or outside the seven-day intake window")
    if request["requested_entry"]["entry_type"] != "individual":
        raise AdmissionError("offline self-service planner admits individual Tier 3 entries only")
    request_bytes = canonical_json(request)
    if len(request_bytes) > 16 * 1024:
        raise AdmissionError("request exceeds the 16 KiB canonical size limit")
    request_digest = hashlib.sha256(request_bytes).hexdigest()
    methods, evidence_digest = validate_evidence(evidence, request, request_digest, now)
    if not isinstance(expected_base_sha, str) or not OBJECT_RE.fullmatch(expected_base_sha):
        raise AdmissionError("expected base SHA must be a lowercase Git object ID")
    if not isinstance(registry, dict) or not isinstance(registry.get("entries"), list):
        raise AdmissionError("registry must contain an entries array")
    handle = request["requester"]["handle"].strip()
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,99}", handle) or handle != request["requester"]["handle"]:
        raise AdmissionError("requester handle must be a trimmed provider-safe identifier")
    for entry in registry["entries"]:
        if not isinstance(entry, dict) or not isinstance(entry.get("handle"), str):
            raise AdmissionError("registry contains a malformed entry")
        if entry["handle"].casefold() == handle.casefold():
            raise AdmissionError("requester is already present in registry")
    requested = request["requested_entry"]
    profile_urls = requested["profile_urls"]
    for url in profile_urls:
        _safe_profile_url(url)
    provider = request["requester"]["provider"]
    provider_hosts = {"github": "github.com", "gitlab": "gitlab.com", "codeberg": "codeberg.org"}
    if urlsplit(profile_urls[0]).hostname != provider_hosts[provider]:
        raise AdmissionError("primary profile URL host does not match requester provider")
    platform_handles = dict(requested.get("platform_handles", {}))
    for platform, platform_handle in platform_handles.items():
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,99}", platform_handle):
            raise AdmissionError(f"invalid {platform} platform handle")
    if provider in platform_handles and platform_handles[provider].casefold() != handle.casefold():
        raise AdmissionError("requester provider handle conflicts with asserted identity")
    platform_handles[provider] = handle
    entry = {
        "handle": handle,
        "tier": 3,
        "type": requested["entry_type"],
        "role": requested["role"],
        "active": True,
        "added_by": "vouch-offline-planner",
        "added_at": now.date().isoformat(),
        "platforms": {key: platform_handles[key] for key in sorted(platform_handles)},
        "url": profile_urls[0],
        "verification": methods,
        "dispatch": {"scope": "none"},
    }
    plan_body = {
        "schema_version": 1,
        "mode": "plan-only",
        "publication_enabled": False,
        "publication_status": "blocked-not-authorized",
        "decision": "plan-only-review-required",
        "operation": OPERATION,
        "repository_id": REPOSITORY_ID,
        "repository": REPOSITORY,
        "target_ref": TARGET_REF,
        "target_path": TARGET_PATH,
        "expected_base_sha": expected_base_sha,
        "request_id": request["request_id"],
        "request_sha256": request_digest,
        "evidence_sha256": evidence_digest,
        "proposed_entry": entry,
        "provider_quota_evidence": "not-inspected",
        "writes_performed": 0,
    }
    return {**plan_body, "plan_sha256": sha256_hex(plan_body)}


def verify_authorization_decision(
    decision: Mapping[str, Any],
    request: Mapping[str, Any],
    plan: Mapping[str, Any],
    trusted_public_keys: Mapping[str, str],
    consumed_decisions: Sequence[str] = (),
    *,
    now: datetime | None = None,
) -> dict[str, Any]:
    """Verify one Ed25519 decision against pinned keys and exact offline inputs.

    consumed_decisions is a read-only snapshot of decision IDs/nonces. This
    function does not reserve or consume either value; atomic durable replay
    prevention must be provided by a separate protected service.
    """
    now = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
    decision = _normalize(dict(decision))
    request = _normalize(dict(request))
    validate_schema(decision, "vouch-authorization-decision.schema.json")
    validate_schema(request, "vouch-intake-request.schema.json")
    if not isinstance(plan, Mapping):
        raise AdmissionError("plan must be an object")
    plan_body = {key: value for key, value in plan.items() if key != "plan_sha256"}
    computed_plan_digest = sha256_hex(plan_body)
    required_plan_fields = {
        "schema_version", "mode", "publication_enabled", "publication_status", "decision",
        "operation", "repository_id", "repository", "target_ref", "target_path",
        "expected_base_sha", "request_id", "request_sha256", "evidence_sha256",
        "proposed_entry", "provider_quota_evidence", "writes_performed", "plan_sha256",
    }
    proposed = plan.get("proposed_entry")
    if (
        set(plan) != required_plan_fields
        or plan.get("plan_sha256") != computed_plan_digest
        or plan.get("schema_version") != 1
        or plan.get("mode") != "plan-only"
        or plan.get("publication_enabled") is not False
        or plan.get("publication_status") != "blocked-not-authorized"
        or plan.get("decision") != "plan-only-review-required"
        or plan.get("operation") != OPERATION
        or plan.get("writes_performed") != 0
        or plan.get("provider_quota_evidence") != "not-inspected"
        or plan.get("repository") != REPOSITORY
        or plan.get("repository_id") != REPOSITORY_ID
        or plan.get("target_ref") != TARGET_REF
        or plan.get("target_path") != TARGET_PATH
        or not isinstance(plan.get("expected_base_sha"), str)
        or not OBJECT_RE.fullmatch(plan.get("expected_base_sha", ""))
        or not isinstance(plan.get("evidence_sha256"), str)
        or not SHA256_RE.fullmatch(plan.get("evidence_sha256", ""))
        or plan.get("request_id") != request["request_id"]
        or plan.get("request_sha256") != sha256_hex(request)
        or not isinstance(proposed, dict)
        or proposed.get("handle") != request["requester"]["handle"]
        or set(proposed) != {
            "handle", "tier", "type", "role", "active", "added_by", "added_at",
            "platforms", "url", "verification", "dispatch",
        }
        or proposed.get("tier") != 3
        or proposed.get("type") != "individual"
        or proposed.get("active") is not True
        or proposed.get("added_by") != "vouch-offline-planner"
        or proposed.get("role") != request["requested_entry"]["role"]
        or proposed.get("dispatch") != {"scope": "none"}
        or not isinstance(proposed.get("platforms"), dict)
        or not isinstance(proposed.get("verification"), list)
        or not proposed.get("verification")
    ):
        raise AdmissionError("plan violates the fixed offline-only policy")
    if decision["decision"] != "approved":
        raise AdmissionError("authorization decision is not approved")
    issued = _parse_time(decision["issued_at"], "decision.issued_at")
    expires = _parse_time(decision["expires_at"], "decision.expires_at")
    if issued > now or expires <= now or expires <= issued:
        raise AdmissionError("authorization decision is future-dated, expired, or invalid")
    if expires - issued > MAX_DECISION_AGE:
        raise AdmissionError("authorization decision lifetime exceeds policy")
    if decision["decision_id"] in consumed_decisions or decision["nonce"] in consumed_decisions:
        raise AdmissionError("authorization decision or nonce is already consumed")
    signature = decision["signature"]
    if signature["algorithm"] != "Ed25519":
        raise AdmissionError("unsupported signature algorithm")
    key_id = signature["key_id"]
    encoded_key = trusted_public_keys.get(key_id)
    if not isinstance(encoded_key, str):
        raise AdmissionError("signing key is not in the trusted-key snapshot")
    try:
        public_key = base64.b64decode(encoded_key, validate=True)
        signature_bytes = base64.b64decode(signature["value"], validate=True)
    except (ValueError, TypeError) as exc:
        raise AdmissionError("invalid base64 key or signature") from exc
    if len(public_key) != 32 or len(signature_bytes) != 64:
        raise AdmissionError("invalid Ed25519 public-key or signature length")
    binding = decision["binding"]
    expected = {
        "request_id": request["request_id"],
        "request_sha256": sha256_hex(request),
        "plan_sha256": plan["plan_sha256"],
        "repository_id": REPOSITORY_ID,
        "repository": REPOSITORY,
        "target_ref": TARGET_REF,
        "expected_base_sha": plan["expected_base_sha"],
        "operation": OPERATION,
    }
    if binding != expected:
        raise AdmissionError("authorization decision does not bind to the exact request and plan")
    signed_payload = {key: value for key, value in decision.items() if key != "signature"}
    try:
        from cryptography.exceptions import InvalidSignature
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

        Ed25519PublicKey.from_public_bytes(public_key).verify(
            signature_bytes, canonical_json(signed_payload)
        )
    except ImportError as exc:
        raise AdmissionError("cryptography package is required; verification fails closed") from exc
    except (InvalidSignature, ValueError) as exc:
        raise AdmissionError("authorization signature verification failed") from exc
    return {
        "verified": True,
        "decision_id": decision["decision_id"],
        "nonce": decision["nonce"],
        "request_sha256": expected["request_sha256"],
        "plan_sha256": expected["plan_sha256"],
        "publication_authorized": False,
        "replay_reservation_performed": False,
        "writes_performed": 0,
    }
