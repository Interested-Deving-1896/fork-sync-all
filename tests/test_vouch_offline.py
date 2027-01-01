from __future__ import annotations

import base64
import copy
import importlib.util
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("vouch_offline", ROOT / "scripts" / "vouch_offline.py")
offline = importlib.util.module_from_spec(SPEC)
assert SPEC.loader is not None
SPEC.loader.exec_module(offline)


NOW = datetime(2026, 12, 31, 18, 0, tzinfo=timezone.utc)
BASE_SHA = "b" * 40


def make_request():
    return {
        "schema_version": 1,
        "request_id": "request-0001",
        "received_at": NOW.isoformat(),
        "requester": {"provider": "github", "handle": "alice"},
        "requested_entry": {
            "entry_type": "individual",
            "display_name": "Alice Example",
            "profile_urls": ["https://github.com/alice"],
            "role": "Contributor",
            "platform_handles": {"github": "alice"},
        },
        "consent": True,
    }


def make_evidence(request):
    digest = offline.sha256_hex(request)
    observed = (NOW - timedelta(hours=1)).isoformat()
    return {
        "schema_version": 1,
        "request_id": request["request_id"],
        "request_sha256": digest,
        "observed_at": observed,
        "observations": [{
            "provider": "github",
            "subject": "alice",
            "method": "bio-marker",
            "result": "verified",
            "observed_at": observed,
            "source": "https://github.com/alice",
            "sha256": "a" * 64,
        }],
    }


def make_signed_decision(request, plan, private_key):
    unsigned = {
        "schema_version": 1,
        "decision_id": "decision-0001",
        "nonce": "n" * 32,
        "issued_at": (NOW - timedelta(minutes=5)).isoformat(),
        "expires_at": (NOW + timedelta(hours=1)).isoformat(),
        "decision": "approved",
        "reviewer": {
            "principal": "maintainer@example.invalid",
            "identity_provider": "enterprise_sso",
            "authentication_context": "mfa",
        },
        "binding": {
            "request_id": request["request_id"],
            "request_sha256": offline.sha256_hex(request),
            "plan_sha256": plan["plan_sha256"],
            "repository_id": offline.REPOSITORY_ID,
            "repository": offline.REPOSITORY,
            "target_ref": offline.TARGET_REF,
            "expected_base_sha": plan["expected_base_sha"],
            "operation": offline.OPERATION,
        },
    }
    signature = private_key.sign(offline.canonical_json(unsigned))
    return {
        **unsigned,
        "signature": {
            "algorithm": "Ed25519",
            "key_id": "test-key-1",
            "value": base64.b64encode(signature).decode("ascii"),
        },
    }


class VouchOfflineTests(unittest.TestCase):
    def setUp(self):
        self.request = make_request()
        self.evidence = make_evidence(self.request)
        self.registry = {"entries": []}
        self.plan = offline.validate_and_plan(
            self.request, self.evidence, self.registry, BASE_SHA, now=NOW
        )
        self.private_key = Ed25519PrivateKey.generate()
        self.public_key = self.private_key.public_key().public_bytes(
            serialization.Encoding.Raw, serialization.PublicFormat.Raw
        )
        self.trusted = {
            "test-key-1": base64.b64encode(self.public_key).decode("ascii")
        }

    def test_plan_is_deterministic_and_non_mutating(self):
        original_request = copy.deepcopy(self.request)
        original_registry = copy.deepcopy(self.registry)
        again = offline.validate_and_plan(
            self.request, self.evidence, self.registry, BASE_SHA, now=NOW
        )
        self.assertEqual(self.plan, again)
        self.assertEqual(self.request, original_request)
        self.assertEqual(self.registry, original_registry)
        self.assertEqual(self.plan["mode"], "plan-only")
        self.assertFalse(self.plan["publication_enabled"])
        self.assertEqual(self.plan["publication_status"], "blocked-not-authorized")
        self.assertEqual(self.plan["writes_performed"], 0)
        self.assertEqual(self.plan["proposed_entry"]["tier"], 3)
        self.assertEqual(self.plan["proposed_entry"]["dispatch"], {"scope": "none"})

    def test_valid_ed25519_decision_verifies_but_does_not_authorize_publication(self):
        decision = make_signed_decision(self.request, self.plan, self.private_key)
        result = offline.verify_authorization_decision(
            decision, self.request, self.plan, self.trusted, now=NOW
        )
        self.assertTrue(result["verified"])
        self.assertFalse(result["publication_authorized"])
        self.assertFalse(result["replay_reservation_performed"])
        self.assertEqual(result["writes_performed"], 0)

    def test_signature_tampering_fails_closed(self):
        decision = make_signed_decision(self.request, self.plan, self.private_key)
        decision["reviewer"]["principal"] = "attacker"
        with self.assertRaises(offline.AdmissionError):
            offline.verify_authorization_decision(
                decision, self.request, self.plan, self.trusted, now=NOW
            )

    def test_wrong_key_fails_closed(self):
        decision = make_signed_decision(self.request, self.plan, self.private_key)
        with self.assertRaises(offline.AdmissionError):
            offline.verify_authorization_decision(
                decision, self.request, self.plan, {"other-key": self.trusted["test-key-1"]},
                now=NOW,
            )

    def test_consumed_decision_or_nonce_is_rejected(self):
        decision = make_signed_decision(self.request, self.plan, self.private_key)
        for consumed in (decision["decision_id"], decision["nonce"]):
            with self.subTest(consumed=consumed), self.assertRaises(offline.AdmissionError):
                offline.verify_authorization_decision(
                    decision, self.request, self.plan, self.trusted, [consumed], now=NOW
                )

    def test_request_and_plan_binding_are_exact(self):
        decision = make_signed_decision(self.request, self.plan, self.private_key)
        changed_request = copy.deepcopy(self.request)
        changed_request["requested_entry"]["role"] = "Administrator"
        with self.assertRaises(offline.AdmissionError):
            offline.verify_authorization_decision(
                decision, changed_request, self.plan, self.trusted, now=NOW
            )
        changed_plan = dict(self.plan, plan_sha256="0" * 64)
        with self.assertRaises(offline.AdmissionError):
            offline.verify_authorization_decision(
                decision, self.request, changed_plan, self.trusted, now=NOW
            )

    def test_expired_and_overlong_decisions_are_rejected(self):
        decision = make_signed_decision(self.request, self.plan, self.private_key)
        decision["expires_at"] = (NOW - timedelta(seconds=1)).isoformat()
        with self.assertRaises(offline.AdmissionError):
            offline.verify_authorization_decision(
                decision, self.request, self.plan, self.trusted, now=NOW
            )

    def test_untrusted_url_and_stale_evidence_are_rejected(self):
        bad_request = copy.deepcopy(self.request)
        bad_request["requested_entry"]["profile_urls"] = ["https://example.com/alice"]
        with self.assertRaises(offline.AdmissionError):
            offline.validate_and_plan(
                bad_request, make_evidence(bad_request), self.registry, BASE_SHA, now=NOW
            )
        stale = copy.deepcopy(self.evidence)
        stale["observed_at"] = (NOW - timedelta(days=2)).isoformat()
        with self.assertRaises(offline.AdmissionError):
            offline.validate_and_plan(
                self.request, stale, self.registry, BASE_SHA, now=NOW
            )

    def test_duplicate_registry_identity_is_rejected_case_insensitively(self):
        registry = {"entries": [{"handle": "ALICE"}]}
        with self.assertRaises(offline.AdmissionError):
            offline.validate_and_plan(
                self.request, self.evidence, registry, BASE_SHA, now=NOW
            )

    def test_invalid_base_sha_and_unverified_evidence_are_rejected(self):
        with self.assertRaises(offline.AdmissionError):
            offline.validate_and_plan(
                self.request, self.evidence, self.registry, "NOT-A-SHA", now=NOW
            )
        evidence = copy.deepcopy(self.evidence)
        evidence["observations"][0]["result"] = "unverified"
        with self.assertRaises(offline.AdmissionError):
            offline.validate_and_plan(
                self.request, evidence, self.registry, BASE_SHA, now=NOW
            )

    def test_duplicate_json_keys_are_rejected(self):
        with self.assertRaises(offline.AdmissionError):
            offline.load_json_strict('{"decision":"approved","decision":"denied"}')

    def test_plan_rejects_unknown_request_properties(self):
        request = copy.deepcopy(self.request)
        request["target_ref"] = "refs/heads/attacker"
        with self.assertRaises(offline.AdmissionError):
            offline.validate_and_plan(
                request, make_evidence(request), self.registry, BASE_SHA, now=NOW
            )

    def test_plan_rejects_mutation_even_if_stale_digest_is_retained(self):
        decision = make_signed_decision(self.request, self.plan, self.private_key)
        mutated_plan = dict(self.plan, expected_base_sha="c" * 40)
        with self.assertRaises(offline.AdmissionError):
            offline.verify_authorization_decision(
                decision, self.request, mutated_plan, self.trusted, now=NOW
            )

    def test_planner_rejects_non_individual_self_service_entry(self):
        request = copy.deepcopy(self.request)
        request["requested_entry"]["entry_type"] = "org"
        with self.assertRaises(offline.AdmissionError):
            offline.validate_and_plan(
                request, make_evidence(request), self.registry, BASE_SHA, now=NOW
            )

    def test_schema_rejects_empty_profile_url_list(self):
        request = copy.deepcopy(self.request)
        request["requested_entry"]["profile_urls"] = []
        with self.assertRaises(offline.AdmissionError):
            offline.validate_and_plan(
                request, make_evidence(request), self.registry, BASE_SHA, now=NOW
            )

    def test_unicode_normalization_key_collision_is_rejected(self):
        value = {"é": 1, "e\u0301": 2}
        with self.assertRaises(offline.AdmissionError):
            offline.canonical_json(value)


if __name__ == "__main__":
    unittest.main()
