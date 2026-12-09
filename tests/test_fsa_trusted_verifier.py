#!/usr/bin/env python3
"""Adversarial offline tests for the FSA #1011 trusted receipt verifier."""
from datetime import datetime, timedelta, timezone
import hashlib
import hmac
import unittest

from scripts.fsa_trusted_verifier import (
    Ed25519SignatureVerifier, HMACSHA256FixtureVerifier, IdentityEvidence, InMemoryReplayStore,
    SignedDecision, TrustKey, TrustedReceiptVerifier, VerificationDenied,
    canonical_json,
)


class Resolver:
    def __init__(self, receipt):
        self.receipt = receipt
    def resolve(self, decision_ref):
        return self.receipt


class Binder:
    def __init__(self, evidence=None):
        self.evidence = evidence or IdentityEvidence(
            "fixture-actor", "fixture-tenant", True, "fixture-issuer", "fixture-context"
        )
    def bind(self, request):
        return self.evidence


class Policy:
    def __init__(self, revision="fixture-policy-r1"):
        self.revision = revision
    def current_revision(self):
        return self.revision


class TrustedVerifierTests(unittest.TestCase):
    def setUp(self):
        self.now = datetime.now(timezone.utc)
        self.expiry = (self.now + timedelta(minutes=5)).isoformat()
        self.key = TrustKey(
            "fixture-key-1", "HMAC-SHA256", b"offline-only-fixture-key",
            self.now - timedelta(days=1), self.now + timedelta(days=1),
        )
        self.request = {
            "schema_version": "1.0.0", "actor_id": "fixture-actor",
            "tenant_id": "fixture-tenant", "scope": "fixture:write",
            "route": "/api/test/write", "method": "POST",
            "target": "fixture://resource/1", "mutation_class": "resource.write",
            "credential_class": "none",
            "input_digest": "sha256:" + hashlib.sha256(b'{"value":1}').hexdigest(),
            "preconditions": {"version": "v1"}, "expires_at": self.expiry,
            "operation_id": "fixture-operation-1", "decision_ref": "fixture-decision-1",
        }
        self.claims = {
            **self.request, "authority_issue": 1011, "authorized": True,
            "policy_revision": "fixture-policy-r1",
        }
        self.verifier = self.build()

    def signed_receipt(self, claims=None, key=None):
        key = key or self.key
        payload = claims or self.claims
        signature = hmac.new(key.material, canonical_json(payload), hashlib.sha256).hexdigest()
        return SignedDecision(payload, key.key_id, key.algorithm, signature)

    def build(self, receipt=None, evidence=None, key=None, replay=None, policy=None):
        receipt = receipt or self.signed_receipt()
        key = key or self.key
        return TrustedReceiptVerifier(
            keyring={key.key_id: key}, signature_verifier=HMACSHA256FixtureVerifier(),
            resolver=Resolver(receipt), identity_binder=Binder(evidence),
            policy_revision_provider=policy or Policy(),
            replay_store=replay or InMemoryReplayStore(),
        )

    def test_receipt_schema_requires_signed_payload_and_key_metadata(self):
        import json
        from pathlib import Path
        schema = json.loads((Path(__file__).resolve().parents[1] / "schemas" / "uaapi-route-authorization-signed-decision.schema.json").read_text())
        self.assertEqual(set(schema["required"]), {"payload", "key_id", "algorithm", "signature"})
        self.assertEqual(set(schema["properties"]["algorithm"]["enum"]), {"Ed25519", "HMAC-SHA256"})
        self.assertEqual(len(schema["allOf"]), 2)
        self.assertIn("policy_revision", schema["properties"]["payload"]["required"])

    def test_exact_signed_decision_is_verified(self):
        result = self.verifier.verify(self.request, self.now)
        self.assertIs(result["authorized"], True)
        self.assertEqual(result["authority_issue"], 1011)
        self.assertEqual(result["operation_id"], self.request["operation_id"])

    def test_canonical_json_rejects_non_finite_numbers(self):
        for value in (float("nan"), float("inf"), float("-inf")):
            with self.subTest(value=value):
                with self.assertRaisesRegex(VerificationDenied, "canonical JSON"):
                    canonical_json({"nested": {"value": value}})

    def test_tampered_signature_is_denied(self):
        receipt = self.signed_receipt()
        bad = SignedDecision(receipt.payload, receipt.key_id, receipt.algorithm, "00" * 32)
        with self.assertRaisesRegex(VerificationDenied, "signature mismatch"):
            self.build(receipt=bad).verify(self.request, self.now)

    def test_unknown_or_revoked_key_is_denied(self):
        revoked = TrustKey(self.key.key_id, self.key.algorithm, self.key.material,
                           self.key.not_before, self.key.not_after, revoked=True)
        with self.assertRaisesRegex(VerificationDenied, "unknown or revoked"):
            self.build(key=revoked).verify(self.request, self.now)

    def test_wrong_authority_is_denied(self):
        claims = dict(self.claims, authority_issue=34)
        with self.assertRaisesRegex(VerificationDenied, "authority"):
            self.build(receipt=self.signed_receipt(claims)).verify(self.request, self.now)

    def test_target_or_mutation_drift_is_denied(self):
        claims = dict(self.claims, target="other-target")
        with self.assertRaisesRegex(VerificationDenied, "target"):
            self.build(receipt=self.signed_receipt(claims)).verify(self.request, self.now)

    def test_input_digest_drift_is_denied(self):
        claims = dict(self.claims, input_digest="sha256:" + "a" * 64)
        with self.assertRaisesRegex(VerificationDenied, "input_digest"):
            self.build(receipt=self.signed_receipt(claims)).verify(self.request, self.now)

    def test_expired_receipt_is_denied(self):
        request = dict(self.request, expires_at="2000-01-01T00:00:00Z")
        with self.assertRaisesRegex(VerificationDenied, "expired"):
            self.verifier.verify(request, self.now)

    def test_untrusted_or_substituted_identity_is_denied(self):
        evidence = IdentityEvidence("different-actor", "fixture-tenant", True, "issuer", "ctx")
        with self.assertRaisesRegex(VerificationDenied, "identity"):
            self.build(evidence=evidence).verify(self.request, self.now)

    def test_unauthenticated_identity_is_denied(self):
        evidence = IdentityEvidence("fixture-actor", "fixture-tenant", False, "issuer", "ctx")
        with self.assertRaisesRegex(VerificationDenied, "identity"):
            self.build(evidence=evidence).verify(self.request, self.now)

    def test_replay_is_denied(self):
        replay = InMemoryReplayStore()
        verifier = self.build(replay=replay)
        verifier.verify(self.request, self.now)
        with self.assertRaisesRegex(VerificationDenied, "replay"):
            verifier.verify(self.request, self.now)

    def test_missing_policy_revision_is_denied(self):
        claims = dict(self.claims, policy_revision="")
        with self.assertRaisesRegex(VerificationDenied, "policy revision"):
            self.build(receipt=self.signed_receipt(claims)).verify(self.request, self.now)

    def test_policy_revision_drift_is_denied(self):
        with self.assertRaisesRegex(VerificationDenied, "revision drift"):
            self.build(policy=Policy("fixture-policy-r2")).verify(self.request, self.now)

    def test_precondition_drift_is_denied(self):
        claims = dict(self.claims, preconditions={"version": "v0"})
        with self.assertRaisesRegex(VerificationDenied, "preconditions"):
            self.build(receipt=self.signed_receipt(claims)).verify(self.request, self.now)

    def test_writer_is_not_reached_when_verification_fails(self):
        writes = []
        try:
            self.build(evidence=IdentityEvidence("wrong", "fixture-tenant", True, "i", "c")).verify(
                self.request, self.now
            )
            writes.append("should-not-run")
        except VerificationDenied:
            pass
        self.assertEqual(writes, [])


class SQLiteReplayStoreTests(unittest.TestCase):
    def setUp(self):
        import tempfile
        from pathlib import Path
        self.tempdir = tempfile.TemporaryDirectory()
        self.addCleanup(self.tempdir.cleanup)
        self.path = Path(self.tempdir.name) / "replay.sqlite3"
        self.now = datetime.now(timezone.utc)

    def test_claim_is_durable_and_duplicate_is_denied(self):
        from scripts.fsa_sqlite_replay_store import SQLiteReplayStore
        expiry = self.now + timedelta(minutes=5)
        self.assertTrue(SQLiteReplayStore(self.path).claim("op-1", expiry, self.now))
        self.assertFalse(SQLiteReplayStore(self.path).claim("op-1", expiry, self.now))

    def test_expired_claim_can_be_reused(self):
        from scripts.fsa_sqlite_replay_store import SQLiteReplayStore
        store = SQLiteReplayStore(self.path)
        old = self.now - timedelta(minutes=1)
        self.assertTrue(store.claim("op-1", old, old - timedelta(minutes=1)))
        self.assertTrue(store.claim("op-1", self.now + timedelta(minutes=5), self.now))

    def test_concurrent_claims_accept_exactly_one(self):
        from concurrent.futures import ThreadPoolExecutor
        from scripts.fsa_sqlite_replay_store import SQLiteReplayStore
        store = SQLiteReplayStore(self.path, timeout=10)
        expiry = self.now + timedelta(minutes=5)
        with ThreadPoolExecutor(max_workers=8) as pool:
            results = list(pool.map(
                lambda _: store.claim("one-operation", expiry, self.now), range(16)
            ))
        self.assertEqual(results.count(True), 1)
        self.assertEqual(results.count(False), 15)

    def test_unavailable_store_raises_fail_closed_error(self):
        from pathlib import Path
        from scripts.fsa_sqlite_replay_store import ReplayStoreUnavailable, SQLiteReplayStore
        missing = Path(self.tempdir.name) / "missing" / "replay.sqlite3"
        with self.assertRaises(ReplayStoreUnavailable):
            SQLiteReplayStore(missing).claim(
                "op-2", self.now + timedelta(minutes=5), self.now
            )

    def test_database_path_must_be_absolute(self):
        from scripts.fsa_sqlite_replay_store import SQLiteReplayStore
        with self.assertRaises(ValueError):
            SQLiteReplayStore("relative/replay.sqlite3")

    def test_database_path_rejects_dangling_symlink(self):
        from scripts.fsa_sqlite_replay_store import SQLiteReplayStore
        link = self.path.parent / "dangling-replay-link.sqlite3"
        try:
            link.symlink_to(self.path.parent / "missing-target.sqlite3")
        except (NotImplementedError, OSError) as exc:
            self.skipTest(f"symlinks unavailable: {exc}")
        with self.assertRaisesRegex(ValueError, "must not be a symlink"):
            SQLiteReplayStore(link)



class Ed25519VerifierTests(TrustedVerifierTests):
    def setUp(self):
        from cryptography.hazmat.primitives import serialization
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
        super().setUp()
        self.private_key = Ed25519PrivateKey.generate()
        public_bytes = self.private_key.public_key().public_bytes(
            encoding=serialization.Encoding.Raw,
            format=serialization.PublicFormat.Raw,
        )
        self.ed_key = TrustKey(
            "fixture-ed25519-key", "Ed25519", public_bytes,
            self.now - timedelta(days=1), self.now + timedelta(days=1),
        )
        signature = self.private_key.sign(canonical_json(self.claims)).hex()
        receipt = SignedDecision(self.claims, self.ed_key.key_id, "Ed25519", signature)
        self.verifier = TrustedReceiptVerifier(
            keyring={self.ed_key.key_id: self.ed_key},
            signature_verifier=Ed25519SignatureVerifier(),
            resolver=Resolver(receipt), identity_binder=Binder(),
            policy_revision_provider=Policy(), replay_store=InMemoryReplayStore(),
        )

    def test_ed25519_signature_is_verified(self):
        result = self.verifier.verify(self.request, self.now)
        self.assertIs(result["authorized"], True)

    def test_ed25519_tampered_signature_is_denied(self):
        bad = SignedDecision(self.claims, self.ed_key.key_id, "Ed25519", "00" * 64)
        verifier = TrustedReceiptVerifier(
            keyring={self.ed_key.key_id: self.ed_key},
            signature_verifier=Ed25519SignatureVerifier(),
            resolver=Resolver(bad), identity_binder=Binder(),
            policy_revision_provider=Policy(), replay_store=InMemoryReplayStore(),
        )
        with self.assertRaises(VerificationDenied):
            verifier.verify(self.request, self.now)

    def test_ed25519_wrong_public_key_is_denied(self):
        from cryptography.hazmat.primitives import serialization
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
        other = Ed25519PrivateKey.generate().public_key().public_bytes(
            encoding=serialization.Encoding.Raw,
            format=serialization.PublicFormat.Raw,
        )
        wrong_key = TrustKey("fixture-ed25519-key", "Ed25519", other,
                             self.ed_key.not_before, self.ed_key.not_after)
        verifier = TrustedReceiptVerifier(
            keyring={wrong_key.key_id: wrong_key},
            signature_verifier=Ed25519SignatureVerifier(),
            resolver=Resolver(self.verifier.resolver.receipt),
            identity_binder=Binder(), policy_revision_provider=Policy(),
            replay_store=InMemoryReplayStore(),
        )
        with self.assertRaises(VerificationDenied):
            verifier.verify(self.request, self.now)


if __name__ == "__main__":
    unittest.main()
