#!/usr/bin/env python3
"""Offline-first FSA #1011 receipt verification contracts.

This module is a verifier core, not an authorization decision point. It accepts
only a receipt resolved by an injected DecisionResolver and binds it to trusted
identity evidence supplied by an injected IdentityBinder. No provider/network,
credential lookup, key custody, persistence, or grant-issuance code lives here.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
import hashlib
import hmac
import json
import re
import threading
from typing import Any, Mapping, Protocol


class VerificationDenied(ValueError):
    """A receipt or its bindings cannot be independently verified."""


def canonical_json(value: Any) -> bytes:
    """Serialize the signed payload deterministically and reject non-JSON numbers."""
    try:
        return json.dumps(
            value, sort_keys=True, separators=(",", ":"), ensure_ascii=False,
            allow_nan=False,
        ).encode("utf-8")
    except (TypeError, ValueError) as exc:
        raise VerificationDenied("payload is not valid canonical JSON") from exc


def parse_time(value: str) -> datetime:
    if not isinstance(value, str) or not value:
        raise VerificationDenied("timestamp missing")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise VerificationDenied("timestamp malformed") from exc
    if parsed.tzinfo is None:
        raise VerificationDenied("timestamp must include timezone")
    return parsed.astimezone(timezone.utc)


@dataclass(frozen=True)
class SignedDecision:
    payload: Mapping[str, Any]
    key_id: str
    algorithm: str
    signature: str


@dataclass(frozen=True)
class TrustKey:
    key_id: str
    algorithm: str
    material: bytes
    not_before: datetime
    not_after: datetime
    revoked: bool = False


@dataclass(frozen=True)
class IdentityEvidence:
    principal_id: str
    tenant_id: str
    authenticated: bool
    issuer: str
    context_id: str


class DecisionResolver(Protocol):
    def resolve(self, decision_ref: str) -> SignedDecision:
        """Resolve an opaque reference to a current #1011 decision receipt."""


class IdentityBinder(Protocol):
    def bind(self, request: Mapping[str, Any]) -> IdentityEvidence:
        """Return independently authenticated identity evidence, never headers."""


class PolicyRevisionProvider(Protocol):
    def current_revision(self) -> str:
        """Return the trusted current #1011 policy revision."""


class SignatureVerifier(Protocol):
    def verify(self, key: TrustKey, message: bytes, signature_hex: str) -> bool:
        """Verify receipt integrity using the algorithm named by the receipt."""


class ReplayStore(Protocol):
    def claim(self, operation_id: str, expires_at: datetime, now: datetime) -> bool:
        """Atomically claim a one-time operation ID; False means already used."""


class HMACSHA256FixtureVerifier:
    """Symmetric fixture verifier; not a production public-key signature scheme."""

    algorithm = "HMAC-SHA256"

    def verify(self, key: TrustKey, message: bytes, signature_hex: str) -> bool:
        if key.algorithm != self.algorithm:
            return False
        expected = hmac.new(key.material, message, hashlib.sha256).hexdigest()
        return hmac.compare_digest(expected, signature_hex)


class Ed25519SignatureVerifier:
    """Public-key Ed25519 verifier backed by the vetted 'cryptography' package.

    TrustKey.material must contain exactly the 32-byte Ed25519 public key.
    Private keys are deliberately never loaded or handled by this verifier.
    """

    algorithm = "Ed25519"

    def verify(self, key: TrustKey, message: bytes, signature_hex: str) -> bool:
        if key.algorithm != self.algorithm or not re.fullmatch(r"[0-9a-f]{128}", signature_hex):
            return False
        try:
            from cryptography.exceptions import InvalidSignature
            from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
        except ImportError:
            return False
        try:
            public_key = Ed25519PublicKey.from_public_bytes(key.material)
            public_key.verify(bytes.fromhex(signature_hex), message)
            return True
        except (ValueError, InvalidSignature):
            return False


class InMemoryReplayStore:
    """Thread-safe, process-local replay fixture; not durable or distributed."""

    def __init__(self) -> None:
        self._seen: dict[str, datetime] = {}
        self._lock = threading.Lock()

    def claim(self, operation_id: str, expires_at: datetime, now: datetime) -> bool:
        with self._lock:
            self._seen = {key: expiry for key, expiry in self._seen.items() if expiry > now}
            if operation_id in self._seen:
                return False
            self._seen[operation_id] = expires_at
            return True


class TrustedReceiptVerifier:
    """Validate a resolved #1011 receipt against exact request and identity."""

    REQUIRED_REQUEST_FIELDS = (
        "schema_version", "actor_id", "tenant_id", "scope", "route", "method",
        "target", "mutation_class", "credential_class", "input_digest",
        "preconditions", "expires_at", "operation_id", "decision_ref",
    )
    CLAIM_BINDINGS = (
        "actor_id", "tenant_id", "scope", "route", "method", "target",
        "mutation_class", "credential_class", "input_digest", "preconditions", "expires_at",
        "operation_id", "decision_ref",
    )

    def __init__(
        self,
        *,
        keyring: Mapping[str, TrustKey],
        signature_verifier: SignatureVerifier,
        resolver: DecisionResolver,
        identity_binder: IdentityBinder,
        policy_revision_provider: PolicyRevisionProvider,
        replay_store: ReplayStore,
    ) -> None:
        self.keyring = keyring
        self.signature_verifier = signature_verifier
        self.resolver = resolver
        self.identity_binder = identity_binder
        self.policy_revision_provider = policy_revision_provider
        self.replay_store = replay_store

    def verify(self, request: Mapping[str, Any], now: datetime | None = None) -> dict[str, Any]:
        if not isinstance(request, Mapping):
            raise VerificationDenied("request must be an object")
        if any(not isinstance(request.get(field), str) or not request[field].strip()
               for field in self.REQUIRED_REQUEST_FIELDS if field != "preconditions"):
            raise VerificationDenied("required request binding missing")
        if request.get("schema_version") != "1.0.0":
            raise VerificationDenied("unsupported request schema")
        if request.get("method") not in {"POST", "PUT", "DELETE"}:
            raise VerificationDenied("unsupported mutation method")
        if not isinstance(request.get("preconditions"), Mapping):
            raise VerificationDenied("preconditions must be an object")
        digest = request.get("input_digest", "")
        if not isinstance(digest, str) or not re.fullmatch(r"sha256:[0-9a-f]{64}", digest):
            raise VerificationDenied("invalid input digest")

        current_value = now or datetime.now(timezone.utc)
        if current_value.tzinfo is None:
            raise VerificationDenied("verification clock must be timezone-aware")
        current = current_value.astimezone(timezone.utc)
        expiry = parse_time(request["expires_at"])
        if expiry <= current:
            raise VerificationDenied("decision expired")

        try:
            identity = self.identity_binder.bind(request)
        except Exception as exc:
            raise VerificationDenied("trusted identity binding unavailable") from exc
        if (
            not isinstance(identity, IdentityEvidence)
            or identity.authenticated is not True
            or not isinstance(identity.issuer, str) or not identity.issuer.strip()
            or not isinstance(identity.context_id, str) or not identity.context_id.strip()
            or identity.principal_id != request["actor_id"]
            or identity.tenant_id != request["tenant_id"]
        ):
            raise VerificationDenied("trusted identity binding failed")

        try:
            receipt = self.resolver.resolve(request["decision_ref"])
        except Exception as exc:
            raise VerificationDenied("current #1011 decision resolution unavailable") from exc
        if not isinstance(receipt, SignedDecision):
            raise VerificationDenied("decision resolver returned no signed receipt")
        key = self.keyring.get(receipt.key_id)
        if key is None or key.revoked or key.key_id != receipt.key_id:
            raise VerificationDenied("unknown or revoked signing key")
        if receipt.algorithm not in {"Ed25519", "HMAC-SHA256"}:
            raise VerificationDenied("unsupported signing algorithm")
        if (
            not isinstance(key.not_before, datetime) or not isinstance(key.not_after, datetime)
            or key.not_before.tzinfo is None or key.not_after.tzinfo is None
            or key.not_before >= key.not_after
            or receipt.algorithm != key.algorithm
            or current < key.not_before.astimezone(timezone.utc)
            or current >= key.not_after.astimezone(timezone.utc)
        ):
            raise VerificationDenied("unsupported or out-of-validity signing key")
        try:
            signature_valid = self.signature_verifier.verify(
                key, canonical_json(receipt.payload), receipt.signature
            )
        except Exception as exc:
            raise VerificationDenied("signature verifier unavailable") from exc
        if signature_valid is not True:
            raise VerificationDenied("receipt signature mismatch")

        claims = receipt.payload
        if claims.get("schema_version") != "1.0.0":
            raise VerificationDenied("unsupported receipt schema")
        if type(claims.get("authority_issue")) is not int or claims["authority_issue"] != 1011:
            raise VerificationDenied("receipt authority is not FSA #1011")
        if type(claims.get("authorized")) is not bool or claims["authorized"] is not True:
            raise VerificationDenied("receipt is not an explicit authorization")
        for field in self.CLAIM_BINDINGS:
            if claims.get(field) != request.get(field):
                raise VerificationDenied(f"receipt binding mismatch: {field}")
        if not isinstance(claims.get("policy_revision"), str) or not claims["policy_revision"].strip():
            raise VerificationDenied("policy revision missing")
        try:
            current_policy_revision = self.policy_revision_provider.current_revision()
        except Exception as exc:
            raise VerificationDenied("current #1011 policy revision unavailable") from exc
        if not isinstance(current_policy_revision, str) or not current_policy_revision.strip():
            raise VerificationDenied("current policy revision unavailable")
        if claims["policy_revision"] != current_policy_revision:
            raise VerificationDenied("policy revision drift")
        if parse_time(claims["expires_at"]) != expiry:
            raise VerificationDenied("receipt expiry mismatch")

        try:
            replay_claimed = self.replay_store.claim(request["operation_id"], expiry, current)
        except Exception as exc:
            raise VerificationDenied("replay protection unavailable") from exc
        if replay_claimed is not True:
            raise VerificationDenied("operation replay detected")

        return {
            "schema_version": "1.0.0",
            "authority_issue": 1011,
            "authorized": True,
            "decision_ref": request["decision_ref"],
            "operation_id": request["operation_id"],
            "input_digest": digest,
            "expires_at": request["expires_at"],
            "policy_revision": claims["policy_revision"],
            "identity_issuer": identity.issuer,
            "identity_context_id": identity.context_id,
        }
