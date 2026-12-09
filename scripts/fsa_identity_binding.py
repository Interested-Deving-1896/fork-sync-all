#!/usr/bin/env python3
"""Offline OIDC/JWT identity-binding adapter contract for FSA authorization.

Cryptographic JWT verification, token sourcing, and nonce/context validation
are injected interfaces. This module performs no network access, JWKS fetch,
credential lookup, token issuance, or authorization decision.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
import math
from typing import Any, Mapping, Protocol

from scripts.fsa_trusted_verifier import IdentityEvidence


class IdentityBindingDenied(ValueError):
    """Authenticated identity evidence is absent, invalid, or mismatched."""


@dataclass(frozen=True)
class VerifiedJWT:
    claims: Mapping[str, Any]
    signature_verified: bool
    key_id: str
    algorithm: str


class IdentityTokenSource(Protocol):
    def token_for(self, request: Mapping[str, Any]) -> str:
        """Return a token from trusted middleware/session context, not raw headers."""


class JWTVerifier(Protocol):
    def verify(self, token: str, allowed_algorithms: frozenset[str]) -> VerifiedJWT:
        """Verify signature against configured, currently trusted keys and return claims."""


class NonceContextVerifier(Protocol):
    def verify(self, request: Mapping[str, Any], claims: Mapping[str, Any]) -> bool:
        """Bind nonce/context claims to server-held request/session context."""


@dataclass(frozen=True)
class IdentityBindingPolicy:
    issuer: str
    audience: str
    allowed_algorithms: frozenset[str]
    max_token_age_seconds: int
    clock_skew_seconds: int = 0
    subject_claim: str = "sub"
    tenant_claim: str = "tenant_id"

    def __post_init__(self) -> None:
        if not isinstance(self.issuer, str) or not self.issuer.strip():
            raise ValueError("issuer must be non-empty")
        if not isinstance(self.audience, str) or not self.audience.strip():
            raise ValueError("audience must be non-empty")
        if (
            not isinstance(self.allowed_algorithms, (set, frozenset))
            or not self.allowed_algorithms
            or any(not isinstance(value, str) or value not in {"EdDSA", "ES256", "RS256"}
                   for value in self.allowed_algorithms)
        ):
            raise ValueError("allowed_algorithms must be a non-empty supported allowlist")
        if type(self.max_token_age_seconds) is not int or not 1 <= self.max_token_age_seconds <= 86400:
            raise ValueError("max_token_age_seconds is out of range")
        if type(self.clock_skew_seconds) is not int or not 0 <= self.clock_skew_seconds <= 300:
            raise ValueError("clock_skew_seconds is out of range")
        if not isinstance(self.subject_claim, str) or not self.subject_claim.strip():
            raise ValueError("subject_claim must be non-empty")
        if not isinstance(self.tenant_claim, str) or not self.tenant_claim.strip():
            raise ValueError("tenant_claim must be non-empty")


class AuthenticatedIdentityBinder:
    """Bind an authorization request to independently verified JWT identity."""

    def __init__(
        self,
        *,
        policy: IdentityBindingPolicy,
        token_source: IdentityTokenSource,
        jwt_verifier: JWTVerifier,
        context_verifier: NonceContextVerifier,
        clock: Any = None,
    ) -> None:
        self.policy = policy
        self.token_source = token_source
        self.jwt_verifier = jwt_verifier
        self.context_verifier = context_verifier
        self.clock = clock or (lambda: datetime.now(timezone.utc))

    def bind(self, request: Mapping[str, Any]) -> IdentityEvidence:
        if not isinstance(request, Mapping):
            raise IdentityBindingDenied("request context unavailable")
        try:
            token = self.token_source.token_for(request)
            if not isinstance(token, str) or not token.strip():
                raise IdentityBindingDenied("authenticated token unavailable")
            verified = self.jwt_verifier.verify(token, self.policy.allowed_algorithms)
        except IdentityBindingDenied:
            raise
        except Exception as exc:
            raise IdentityBindingDenied("JWT verification or trusted token sourcing unavailable") from exc

        if (
            not isinstance(verified, VerifiedJWT)
            or verified.signature_verified is not True
            or not isinstance(verified.key_id, str) or not verified.key_id.strip()
            or not isinstance(verified.algorithm, str)
            or verified.algorithm not in self.policy.allowed_algorithms
            or not isinstance(verified.claims, Mapping)
        ):
            raise IdentityBindingDenied("JWT signature, key ID, algorithm, or claims are untrusted")

        claims = verified.claims
        issuer = claims.get("iss")
        audience = claims.get("aud")
        subject = claims.get(self.policy.subject_claim)
        tenant = claims.get(self.policy.tenant_claim)
        if issuer != self.policy.issuer:
            raise IdentityBindingDenied("JWT issuer mismatch")
        audiences = {audience} if isinstance(audience, str) else (
            set(audience) if isinstance(audience, list) and all(isinstance(v, str) for v in audience) else set()
        )
        if self.policy.audience not in audiences:
            raise IdentityBindingDenied("JWT audience mismatch")
        if not isinstance(subject, str) or not subject.strip():
            raise IdentityBindingDenied("JWT subject missing")
        if not isinstance(tenant, str) or not tenant.strip():
            raise IdentityBindingDenied("JWT tenant binding missing")

        exp, iat, nbf = claims.get("exp"), claims.get("iat"), claims.get("nbf")
        if any(type(value) not in {int, float} for value in (exp, iat, nbf)):
            raise IdentityBindingDenied("JWT exp, iat, and nbf must be numeric dates")
        if any(not math.isfinite(value) for value in (exp, iat, nbf)):
            raise IdentityBindingDenied("JWT exp, iat, and nbf must be finite numeric dates")
        current_value = self.clock()
        if not isinstance(current_value, datetime) or current_value.tzinfo is None:
            raise IdentityBindingDenied("identity verification clock must be timezone-aware")
        now = current_value.astimezone(timezone.utc).timestamp()
        skew = self.policy.clock_skew_seconds
        if exp <= now - skew:
            raise IdentityBindingDenied("JWT expired")
        if nbf > now + skew or iat > now + skew:
            raise IdentityBindingDenied("JWT is not yet valid")
        if now - iat > self.policy.max_token_age_seconds + skew:
            raise IdentityBindingDenied("JWT exceeds maximum token age")
        if iat >= exp or nbf >= exp:
            raise IdentityBindingDenied("JWT time claims are inconsistent")

        nonce = claims.get("nonce")
        context_id = claims.get("context_id")
        if not isinstance(nonce, str) or not nonce.strip():
            raise IdentityBindingDenied("JWT nonce missing")
        if not isinstance(context_id, str) or not context_id.strip():
            raise IdentityBindingDenied("JWT context binding missing")
        try:
            context_valid = self.context_verifier.verify(request, claims)
        except Exception as exc:
            raise IdentityBindingDenied("nonce/context verification unavailable") from exc
        if context_valid is not True:
            raise IdentityBindingDenied("nonce/context binding mismatch")

        return IdentityEvidence(
            principal_id=subject,
            tenant_id=tenant,
            authenticated=True,
            issuer=issuer,
            context_id=context_id,
        )
