"""Offline adversarial tests for standards-based identity binding."""
from datetime import datetime, timedelta, timezone
import unittest

from scripts.fsa_identity_binding import (
    AuthenticatedIdentityBinder, IdentityBindingDenied, IdentityBindingPolicy, VerifiedJWT,
)


NOW = datetime(2026, 12, 8, 20, 0, tzinfo=timezone.utc)


class TokenSource:
    def __init__(self, token="synthetic.jwt.token"):
        self.token = token
    def token_for(self, request):
        return self.token


class JWTVerifier:
    def __init__(self, claims=None, signature_verified=True, key_id="fixture-kid", algorithm="EdDSA"):
        now = NOW.timestamp()
        self.claims = claims or {
            "iss": "https://identity.example.test",
            "aud": ["fsa-api", "other-client"],
            "sub": "principal-123",
            "tenant_id": "tenant-456",
            "iat": now - 30,
            "nbf": now - 30,
            "exp": now + 300,
            "nonce": "server-nonce",
            "context_id": "session-context",
        }
        self.signature_verified = signature_verified
        self.key_id = key_id
        self.algorithm = algorithm
    def verify(self, token, allowed_algorithms):
        return VerifiedJWT(self.claims, self.signature_verified, self.key_id, self.algorithm)


class ContextVerifier:
    def __init__(self, valid=True):
        self.valid = valid
    def verify(self, request, claims):
        return self.valid and request.get("server_nonce") == claims.get("nonce") and request.get("server_context") == claims.get("context_id")


class IdentityBindingTests(unittest.TestCase):
    def setUp(self):
        self.policy = IdentityBindingPolicy(
            issuer="https://identity.example.test",
            audience="fsa-api",
            allowed_algorithms=frozenset({"EdDSA", "ES256"}),
            max_token_age_seconds=600,
            clock_skew_seconds=5,
        )
        self.request = {"server_nonce": "server-nonce", "server_context": "session-context"}
        self.binder = self.build()

    def build(self, claims=None, **kwargs):
        return AuthenticatedIdentityBinder(
            policy=self.policy,
            token_source=kwargs.get("source", TokenSource()),
            jwt_verifier=kwargs.get("verifier", JWTVerifier(claims=claims)),
            context_verifier=kwargs.get("context", ContextVerifier()),
            clock=lambda: NOW,
        )

    def test_binds_verified_subject_tenant_issuer_and_context(self):
        evidence = self.binder.bind(self.request)
        self.assertTrue(evidence.authenticated)
        self.assertEqual(evidence.principal_id, "principal-123")
        self.assertEqual(evidence.tenant_id, "tenant-456")
        self.assertEqual(evidence.issuer, "https://identity.example.test")
        self.assertEqual(evidence.context_id, "session-context")

    def test_rejects_unverified_signature_or_missing_key_id(self):
        for verifier in (
            JWTVerifier(signature_verified=False),
            JWTVerifier(key_id=""),
        ):
            with self.assertRaises(IdentityBindingDenied):
                self.build(verifier=verifier).bind(self.request)

    def test_rejects_unsupported_algorithm(self):
        with self.assertRaisesRegex(IdentityBindingDenied, "algorithm"):
            self.build(verifier=JWTVerifier(algorithm="none")).bind(self.request)

    def test_rejects_malformed_algorithm_metadata_and_policy(self):
        with self.assertRaises(ValueError):
            IdentityBindingPolicy(
                issuer="issuer", audience="audience",
                allowed_algorithms=["EdDSA"], max_token_age_seconds=60,
            )
        malformed = JWTVerifier()
        malformed.algorithm = []
        with self.assertRaises(IdentityBindingDenied):
            self.build(verifier=malformed).bind(self.request)

    def test_rejects_issuer_and_audience_mismatch(self):
        for claims, message in (
            ({"iss": "wrong"}, "issuer"),
            ({"iss": "https://identity.example.test", "aud": "wrong"}, "audience"),
        ):
            base = dict(JWTVerifier().claims)
            base.update(claims)
            with self.assertRaisesRegex(IdentityBindingDenied, message):
                self.build(claims=base).bind(self.request)

    def test_rejects_missing_subject_or_tenant(self):
        for field in ("sub", "tenant_id"):
            claims = dict(JWTVerifier().claims)
            claims.pop(field)
            with self.assertRaises(IdentityBindingDenied):
                self.build(claims=claims).bind(self.request)

    def test_rejects_expired_future_or_overage_tokens(self):
        base = dict(JWTVerifier().claims)
        cases = [
            ({**base, "exp": NOW.timestamp() - 10}, "expired"),
            ({**base, "nbf": NOW.timestamp() + 10}, "not yet valid"),
            ({**base, "iat": NOW.timestamp() + 10}, "not yet valid"),
            ({**base, "iat": NOW.timestamp() - 1000}, "maximum token age"),
        ]
        for claims, message in cases:
            with self.subTest(message=message), self.assertRaisesRegex(IdentityBindingDenied, message):
                self.build(claims=claims).bind(self.request)

    def test_rejects_missing_or_malformed_numeric_time_claims(self):
        for field, value in (("exp", "tomorrow"), ("iat", True), ("nbf", None)):
            claims = dict(JWTVerifier().claims)
            claims[field] = value
            with self.assertRaisesRegex(IdentityBindingDenied, "numeric dates"):
                self.build(claims=claims).bind(self.request)

    def test_rejects_non_finite_numeric_time_claims(self):
        for field, value in (("exp", float("inf")), ("iat", float("nan")), ("nbf", float("-inf"))):
            claims = dict(JWTVerifier().claims)
            claims[field] = value
            with self.assertRaisesRegex(IdentityBindingDenied, "finite numeric dates"):
                self.build(claims=claims).bind(self.request)

    def test_rejects_nonce_or_context_mismatch(self):
        with self.assertRaisesRegex(IdentityBindingDenied, "nonce/context"):
            self.build(context=ContextVerifier(False)).bind(self.request)
        claims = dict(JWTVerifier().claims)
        claims["nonce"] = "attacker-nonce"
        with self.assertRaisesRegex(IdentityBindingDenied, "nonce/context"):
            self.build(claims=claims).bind(self.request)

    def test_rejects_empty_token_and_unavailable_token_source(self):
        with self.assertRaisesRegex(IdentityBindingDenied, "token unavailable"):
            self.build(source=TokenSource("")).bind(self.request)
        class BrokenSource:
            def token_for(self, request):
                raise RuntimeError("no trusted session")
        with self.assertRaisesRegex(IdentityBindingDenied, "token sourcing"):
            self.build(source=BrokenSource()).bind(self.request)

    def test_rejects_naive_clock(self):
        binder = AuthenticatedIdentityBinder(
            policy=self.policy, token_source=TokenSource(), jwt_verifier=JWTVerifier(),
            context_verifier=ContextVerifier(), clock=lambda: datetime(2026, 12, 8),
        )
        with self.assertRaisesRegex(IdentityBindingDenied, "timezone-aware"):
            binder.bind(self.request)


if __name__ == "__main__":
    unittest.main()
