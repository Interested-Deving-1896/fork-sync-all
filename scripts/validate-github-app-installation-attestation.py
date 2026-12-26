#!/usr/bin/env python3
"""Offline structural and cross-binding validator for GitHub App installation attestations.

This tool does not verify Ed25519 signatures, query GitHub, verify identities,
inspect private keys, or grant installation/operation authorization.
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import json
import re
import sys
from datetime import datetime
from pathlib import Path
from typing import Any


class AttestationError(ValueError):
    pass


def _unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise AttestationError("duplicate JSON object key")
        result[key] = value
    return result


def _load(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=_unique_object)


def _time(value: Any, field: str) -> datetime:
    if not isinstance(value, str):
        raise AttestationError(f"{field} must be an ISO-8601 timestamp")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise AttestationError(f"{field} must be an ISO-8601 timestamp") from exc
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise AttestationError(f"{field} must include a timezone")
    return parsed


def _canonical_digest(value: dict[str, Any]) -> str:
    encoded = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def _object(value: Any, field: str) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise AttestationError(f"{field} must be an object")
    return value


def _digest(value: Any, field: str) -> str:
    try:
        return _canonical_digest(value)
    except (TypeError, ValueError, OverflowError) as exc:
        raise AttestationError(f"{field} is not valid canonical JSON") from exc


def validate(attestation: dict[str, Any], profile: dict[str, Any], now: datetime | None = None) -> dict[str, Any]:
    attestation = _object(attestation, "attestation envelope")
    profile = _object(profile, "profile")
    if set(attestation) != {"schema_version", "attestation_id", "status", "signed_payload", "signature"}:
        raise AttestationError("attestation envelope has missing or unknown fields")
    if attestation["schema_version"] != "1.0" or attestation["status"] != "candidate":
        raise AttestationError("attestation must use schema 1.0 and remain candidate")
    if not isinstance(attestation["attestation_id"], str) or len(attestation["attestation_id"]) < 8:
        raise AttestationError("attestation_id is invalid")
    payload = _object(attestation["signed_payload"], "signed_payload")
    signature = _object(attestation["signature"], "signature")
    binding = _object(payload.get("profile_binding"), "profile_binding")
    if binding.get("profile_id") != profile.get("profile_id") or binding.get("profile_version") != profile.get("profile_version"):
        raise AttestationError("attestation profile identity/version mismatch")
    if binding.get("profile_sha256") != _digest(profile, "profile"):
        raise AttestationError("attestation profile digest mismatch")
    vendor = _object(payload.get("vendor_binding"), "vendor_binding")
    if vendor != profile.get("vendor_binding"):
        raise AttestationError("attestation FSA vendor identity binding mismatch")
    app = _object(payload.get("app_identity"), "app_identity")
    expected_app = _object(profile.get("app_identity"), "profile.app_identity")
    if app.get("app_id") != expected_app.get("app_id") or app.get("slug") != expected_app.get("slug"):
        raise AttestationError("attestation App identity mismatch")
    owner = _object(payload.get("app_owner"), "app_owner")
    expected_owner = _object(profile.get("ownership"), "profile.ownership")
    if owner.get("account") != expected_owner.get("owner_account") or owner.get("account_type") != expected_owner.get("owner_type"):
        raise AttestationError("attestation App owner mismatch")
    installation = _object(payload.get("installation"), "installation")
    repo_ids = installation.get("repository_ids")
    if installation.get("repository_selection") != "selected" or not isinstance(repo_ids, list) or not repo_ids:
        raise AttestationError("installation must use an explicit non-empty selected repository set")
    if any(not isinstance(item, int) or isinstance(item, bool) or item <= 0 for item in repo_ids) or len(repo_ids) != len(set(repo_ids)):
        raise AttestationError("repository_ids must be unique positive integers")
    relationships = installation.get("repository_relationships")
    if not isinstance(relationships, list) or len(relationships) != len(repo_ids):
        raise AttestationError("every selected repository requires exactly one FSA vendor relationship binding")
    relationship_ids = []
    allowed_classes = set(profile.get("installation_policy", {}).get("allowed_repository_classes", []))
    for relationship in relationships:
        item = _object(relationship, "repository_relationship")
        repository_id = item.get("repository_id")
        relationship_class = item.get("relationship_class")
        if not isinstance(repository_id, int) or isinstance(repository_id, bool) or repository_id <= 0:
            raise AttestationError("relationship repository_id must be a positive integer")
        if relationship_class not in allowed_classes:
            raise AttestationError("repository relationship class is not admitted by the candidate profile")
        if not isinstance(item.get("canonical_source"), str) or not item["canonical_source"].strip() or not isinstance(item.get("provenance_ref"), str) or not item["provenance_ref"].strip():
            raise AttestationError("repository relationship requires canonical_source and provenance_ref")
        relationship_ids.append(repository_id)
    if len(relationship_ids) != len(set(relationship_ids)) or set(relationship_ids) != set(repo_ids):
        raise AttestationError("repository relationship bindings must exactly match selected repository IDs")
    if not isinstance(installation.get("installation_id"), int) or isinstance(installation.get("installation_id"), bool) or installation["installation_id"] <= 0:
        raise AttestationError("installation_id must be a positive integer")
    state = _object(payload.get("observed_state"), "observed_state")
    permissions = state.get("permissions")
    if not isinstance(permissions, dict) or not permissions:
        raise AttestationError("observed permissions are required")
    for name, level in permissions.items():
        if not isinstance(name, str) or not isinstance(level, str) or level not in {"none", "read", "write"}:
            raise AttestationError("observed permission level is invalid")
    features = _object(state.get("features"), "observed_state.features")
    if any(not isinstance(features.get(k), bool) for k in ("oauth", "device_flow", "webhook")) or set(features) != {"oauth", "device_flow", "webhook"}:
        raise AttestationError("observed OAuth, Device Flow, and webhook states are required")
    evidence = _object(payload.get("evidence"), "evidence")
    metadata = _object(evidence.get("metadata_readback"), "metadata_readback")
    owner_identity = _object(evidence.get("owner_identity"), "owner_identity")
    permission_review = _object(evidence.get("permission_review"), "permission_review")
    key = _object(evidence.get("private_key_custody"), "private_key_custody")
    if metadata.get("source") != "github_authenticated_api" or metadata.get("pagination_complete") is not True:
        raise AttestationError("authenticated, pagination-complete metadata evidence is required")
    if owner_identity.get("verified") is not True:
        raise AttestationError("independent App owner identity evidence is required")
    if permission_review.get("approved") is not True:
        raise AttestationError("permission-diff review approval is required")
    if key.get("present") is not True or not key.get("custody_reference") or not re.fullmatch(r"[A-Fa-f0-9:]{32,128}", str(key.get("public_fingerprint", ""))):
        raise AttestationError("non-secret private-key custody reference and public fingerprint are required")
    if features["webhook"]:
        webhook_challenge = evidence.get("webhook_challenge")
        if not isinstance(webhook_challenge, dict) or webhook_challenge.get("verified") is not True:
            raise AttestationError("enabled webhook requires a verified receiver challenge")
    # Compare reported installation state to the exact versioned candidate baseline.
    # This comparison is still over supplied evidence, not an authenticated observation.
    if permissions != profile.get("permissions"):
        raise AttestationError("observed permissions drift from the candidate profile")
    if state.get("events") != profile.get("events"):
        raise AttestationError("observed webhook events drift from the candidate profile")
    if features != profile.get("features"):
        raise AttestationError("observed feature flags drift from the candidate profile")
    approvals = payload.get("approvals")
    if not isinstance(approvals, list) or not any(
        isinstance(item, dict) and item.get("role") == "installation_owner" and item.get("account") == installation.get("account")
        for item in approvals
    ):
        raise AttestationError("exact installation-owner approval is required")
    issued = _time(payload.get("issued_at"), "issued_at")
    expires = _time(payload.get("expires_at"), "expires_at")
    observed = _time(state.get("observed_at"), "observed_at")
    _time(metadata.get("collected_at"), "metadata_readback.collected_at")
    _time(owner_identity.get("verified_at"), "owner_identity.verified_at")
    _time(permission_review.get("reviewed_at"), "permission_review.reviewed_at")
    for index, approval in enumerate(approvals):
        if not isinstance(approval, dict):
            raise AttestationError("approval entries must be objects")
        _time(approval.get("approved_at"), f"approvals[{index}].approved_at")
    if expires <= issued or observed > expires:
        raise AttestationError("attestation time window is invalid")
    current = now or datetime.now().astimezone()
    if current.tzinfo is None or current.utcoffset() is None:
        raise AttestationError("validation clock must include a timezone")
    if expires <= current:
        raise AttestationError("attestation is expired")
    if issued > current:
        raise AttestationError("attestation is not yet valid")
    if set(signature) != {"algorithm", "key_id", "payload_sha256", "value"} or signature.get("algorithm") != "Ed25519" or not isinstance(signature.get("key_id"), str) or not signature.get("key_id"):
        raise AttestationError("signature metadata must identify an Ed25519 key")
    if signature.get("payload_sha256") != _digest(payload, "signed payload"):
        raise AttestationError("signed payload digest mismatch")
    try:
        raw_signature = base64.b64decode(signature.get("value", ""), validate=True)
    except (ValueError, TypeError):
        raise AttestationError("signature must be valid base64")
    if len(raw_signature) != 64:
        raise AttestationError("Ed25519 signature must decode to 64 bytes")
    return {
        "schema_version": "1.0",
        "valid": True,
        "attestation_id": attestation["attestation_id"],
        "installation_id": installation["installation_id"],
        "repository_count": len(repo_ids),
        "repository_relationship_classes": sorted({item["relationship_class"] for item in relationships}),
        "status": "candidate",
        "signature_status": "not_cryptographically_verified",
        "installation_verification": "not_verified",
        "installation_authorization": "not_granted",
        "reported_state_matches_profile": True,
        "execution_enabled": False,
        "limitations": [
            "Reported profile parity is a comparison of supplied values, not authenticated verification.",
            "This validator checks structure and cross-binding only; it does not verify the Ed25519 signature.",
            "GitHub metadata, owner identity, permission review, and key-custody evidence remain unverified claims until independently checked.",
            "The envelope and signature never grant FSA #1011 mutation authority.",
            "FSA vendor identity and relationship labels are evidence bindings, not GitHub ownership or authorization."
        ]
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("attestation", type=Path)
    parser.add_argument("--profile", type=Path, default=Path("config/github-app-profile-fsa-candidate.json"))
    args = parser.parse_args()
    try:
        result = validate(_load(args.attestation), _load(args.profile))
    except (OSError, json.JSONDecodeError, AttestationError, TypeError, KeyError) as exc:
        print(f"error: {type(exc).__name__}", file=sys.stderr)
        return 2
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
