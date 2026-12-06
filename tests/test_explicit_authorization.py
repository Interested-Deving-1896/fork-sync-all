import unittest
from datetime import datetime, timezone, timedelta

from fsa.explicit_authorization import (
    AUTHORITY, canonical_digest, normalize_request, prepare_request,
    validate_decision_reference,
)


class ExplicitAuthorizationTests(unittest.TestCase):
    def setUp(self):
        self.request = {
            "schema_version": "1.0", "authority": AUTHORITY,
            "request_id": "req-001", "operation_id": "op-001",
            "target": "repo:owner/project", "operation": "update-file",
            "ref": "refs/heads/feature", "inputs_sha256": "a" * 64,
            "plan_sha256": "b" * 64, "mutation_class": "source-write",
            "credential_class": "github-app-installation",
            "preconditions_sha256": "c" * 64,
            "expires_at": "2026-12-07T00:00:00Z",
            "scope": {"repository": "owner/project", "path": "README.md"},
        }
        self.now = datetime(2026, 12, 6, 12, tzinfo=timezone.utc)

    def reference(self, prepared):
        request = prepared["request"]
        return {
            "authority": AUTHORITY, "request_sha256": prepared["request_sha256"],
            "request_id": request["request_id"], "operation_id": request["operation_id"],
            "target": request["target"], "operation": request["operation"],
            "ref": request["ref"], "plan_sha256": request["plan_sha256"],
            "mutation_class": request["mutation_class"],
            "credential_class": request["credential_class"],
            "preconditions_sha256": request["preconditions_sha256"],
            "scope": request["scope"], "status": "approved",
            "expires_at": "2026-12-07T00:00:00Z", "decision_id": "opaque-decision-1",
        }

    def test_prepare_is_canonical_and_never_authorizes(self):
        prepared = prepare_request(self.request)
        self.assertEqual(prepared["request_sha256"], canonical_digest(normalize_request(self.request)))
        self.assertEqual(prepared["authorization_decision"], "not_evaluated")
        self.assertFalse(prepared["permission_granted"])
        self.assertFalse(prepared["writer_allowed"])

    def test_rejects_missing_binding_and_mutable_hash(self):
        bad = dict(self.request)
        bad.pop("target")
        with self.assertRaises(ValueError):
            normalize_request(bad)
        bad = dict(self.request, plan_sha256="main")
        with self.assertRaises(ValueError):
            normalize_request(bad)

    def test_missing_reference_or_verifier_fails_closed(self):
        prepared = prepare_request(self.request)
        self.assertEqual(validate_decision_reference(prepared, None, None)["status"], "blocked")
        self.assertEqual(validate_decision_reference(prepared, self.reference(prepared), None)["status"], "blocked")

    def test_exact_target_and_plan_binding_required(self):
        prepared = prepare_request(self.request)
        ref = self.reference(prepared)
        ref["target"] = "repo:other/project"
        result = validate_decision_reference(prepared, ref, lambda *_: True, now=self.now)
        self.assertEqual(result["status"], "blocked")

    def test_unapproved_expired_and_unverified_references_block(self):
        prepared = prepare_request(self.request)
        ref = self.reference(prepared)
        ref["status"] = "pending"
        self.assertEqual(validate_decision_reference(prepared, ref, lambda *_: True, now=self.now)["status"], "blocked")
        ref = self.reference(prepared)
        ref["expires_at"] = "2026-12-06T11:00:00Z"
        self.assertEqual(validate_decision_reference(prepared, ref, lambda *_: True, now=self.now)["status"], "blocked")
        ref = self.reference(prepared)
        self.assertEqual(validate_decision_reference(prepared, ref, lambda *_: False, now=self.now)["status"], "blocked")

    def test_verified_reference_is_evidence_not_writer_permission(self):
        prepared = prepare_request(self.request)
        result = validate_decision_reference(prepared, self.reference(prepared),
                                             lambda *_: True, now=self.now)
        self.assertEqual(result["status"], "evidence_verified")
        self.assertFalse(result["permission_granted"])
        self.assertFalse(result["writer_allowed"])
        self.assertTrue(result["writer_boundary_recheck_required"])

    def test_tampered_prepared_request_digest_blocks(self):
        prepared = prepare_request(self.request)
        prepared["request"]["target"] = "repo:tampered"
        result = validate_decision_reference(prepared, self.reference(prepare_request(self.request)),
                                             lambda *_: True, now=self.now)
        self.assertEqual(result["status"], "blocked")

    def test_scope_credential_and_authorization_window_are_bound(self):
        prepared = prepare_request(self.request)
        ref = self.reference(prepared)
        ref["scope"] = {"repository": "owner/other"}
        self.assertEqual(validate_decision_reference(prepared, ref, lambda *_: True, now=self.now)["status"], "blocked")
        ref = self.reference(prepared)
        ref["credential_class"] = "personal-token"
        self.assertEqual(validate_decision_reference(prepared, ref, lambda *_: True, now=self.now)["status"], "blocked")
        ref = self.reference(prepared)
        ref["expires_at"] = "2026-12-08T00:00:00Z"
        self.assertEqual(validate_decision_reference(prepared, ref, lambda *_: True, now=self.now)["status"], "blocked")


if __name__ == "__main__":
    unittest.main()
