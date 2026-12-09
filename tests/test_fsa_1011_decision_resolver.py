"""Offline adversarial tests for provenance-bound FSA #1011 decision resolution."""
from copy import deepcopy
from datetime import datetime, timedelta, timezone
import hashlib
import unittest

from scripts.fsa_1011_decision_resolver import (
    DecisionEvidenceDenied, FSA1011DecisionResolver,
)


NOW = datetime(2026, 12, 8, 20, 0, tzinfo=timezone.utc)
DECISION_REF = "fsa1011-comment:9001:decision-abc"


def snapshot():
    payload = {
        "schema_version": "1.0.0",
        "authority_issue": 1011,
        "authorized": True,
        "actor_id": "fixture-actor",
        "tenant_id": "fixture-tenant",
        "scope": "fixture:write",
        "route": "/api/write",
        "method": "POST",
        "target": "fixture://resource/1",
        "mutation_class": "resource.write",
        "credential_class": "none",
        "input_digest": "sha256:" + hashlib.sha256(b"fixture").hexdigest(),
        "preconditions": {"version": "v1"},
        "expires_at": "2026-12-08T20:05:00Z",
        "operation_id": "fixture-operation",
        "decision_ref": DECISION_REF,
        "policy_revision": "policy-r1",
    }
    return {
        "schema_version": "1.0.0",
        "repository": {"full_name": "Interested-Deving-1896/fork-sync-all", "id": 1168744302},
        "issue": {"number": 1011, "state": "open", "updated_at": "2026-12-08T19:59:00Z"},
        "snapshot": {
            "observed_at": "2026-12-08T20:00:00Z",
            "latest_comment_id": 9001,
            "policy_revision": "policy-r1",
            "complete": True,
            "pagination_complete": True,
        },
        "active_decision_refs": [DECISION_REF],
        "comments": [{
            "comment_id": 9001,
            "author_id": 202036334,
            "author_login": "Interested-Deving-1896",
            "created_at": "2026-12-08T19:58:00Z",
            "comment_url": "https://github.com/Interested-Deving-1896/fork-sync-all/issues/1011#issuecomment-9001",
            "body_sha256": hashlib.sha256(b"structured decision").hexdigest(),
            "decision_ref": DECISION_REF,
            "policy_revision": "policy-r1",
            "decision_status": "authorized",
            "signed_receipt": {
                "payload": payload,
                "key_id": "fixture-key",
                "algorithm": "Ed25519",
                "signature": "a" * 128,
            },
        }],
    }


class Source:
    def __init__(self, value=None, error=False):
        self.value = value or snapshot()
        self.error = error
    def read_snapshot(self):
        if self.error:
            raise RuntimeError("offline source unavailable")
        return self.value


class Authenticator:
    def __init__(self, valid=True):
        self.valid = valid
    def verify(self, value):
        return self.valid


class DecisionResolverTests(unittest.TestCase):
    def build(self, value=None, *, authenticated=True, source_error=False, now=NOW):
        return FSA1011DecisionResolver(
            source=Source(value, source_error),
            authenticator=Authenticator(authenticated),
            max_snapshot_age=timedelta(minutes=5),
            clock=lambda: now,
        )

    def test_resolves_exact_owner_authored_current_signed_receipt(self):
        result = self.build().resolve(DECISION_REF)
        self.assertEqual(result.key_id, "fixture-key")
        self.assertEqual(result.algorithm, "Ed25519")
        self.assertEqual(result.payload["authority_issue"], 1011)
        self.assertEqual(result.payload["decision_ref"], DECISION_REF)

    def test_unavailable_or_unauthenticated_snapshot_denies(self):
        with self.assertRaisesRegex(DecisionEvidenceDenied, "unavailable"):
            self.build(source_error=True).resolve(DECISION_REF)
        with self.assertRaisesRegex(DecisionEvidenceDenied, "provenance"):
            self.build(authenticated=False).resolve(DECISION_REF)

    def test_rejects_wrong_repository_or_issue(self):
        for section, field, value in (
            ("repository", "id", 123),
            ("issue", "number", 34),
        ):
            data = snapshot()
            data[section][field] = value
            with self.assertRaises(DecisionEvidenceDenied):
                self.build(data).resolve(DECISION_REF)

    def test_rejects_closed_or_incomplete_authority_evidence(self):
        data = snapshot()
        data["issue"]["state"] = "closed"
        with self.assertRaisesRegex(DecisionEvidenceDenied, "not open"):
            self.build(data).resolve(DECISION_REF)
        data = snapshot()
        data["snapshot"]["pagination_complete"] = False
        with self.assertRaisesRegex(DecisionEvidenceDenied, "incomplete"):
            self.build(data).resolve(DECISION_REF)

    def test_rejects_stale_future_or_pre_update_snapshot(self):
        data = snapshot()
        data["snapshot"]["observed_at"] = "2026-12-08T19:00:00Z"
        with self.assertRaisesRegex(DecisionEvidenceDenied, "stale"):
            self.build(data).resolve(DECISION_REF)
        data = snapshot()
        data["snapshot"]["observed_at"] = "2026-12-08T20:01:00Z"
        with self.assertRaisesRegex(DecisionEvidenceDenied, "future-dated"):
            self.build(data).resolve(DECISION_REF)
        data = snapshot()
        data["issue"]["updated_at"] = "2026-12-08T20:00:01Z"
        with self.assertRaisesRegex(DecisionEvidenceDenied, "predates"):
            self.build(data).resolve(DECISION_REF)

    def test_rejects_non_owner_comment_and_wrong_comment_url(self):
        data = snapshot()
        data["comments"][0]["author_id"] = 999
        with self.assertRaisesRegex(DecisionEvidenceDenied, "missing or ambiguous"):
            self.build(data).resolve(DECISION_REF)
        data = snapshot()
        data["comments"][0]["comment_url"] += "-wrong"
        with self.assertRaisesRegex(DecisionEvidenceDenied, "URL mismatch"):
            self.build(data).resolve(DECISION_REF)

    def test_rejects_duplicate_comment_and_decision_ids(self):
        data = snapshot()
        data["comments"].append(deepcopy(data["comments"][0]))
        with self.assertRaisesRegex(DecisionEvidenceDenied, "duplicate or invalid comment"):
            self.build(data).resolve(DECISION_REF)
        data = snapshot()
        duplicate = deepcopy(data["comments"][0])
        duplicate["comment_id"] = 9002
        duplicate["comment_url"] = duplicate["comment_url"].replace("9001", "9002")
        data["comments"].append(duplicate)
        data["snapshot"]["latest_comment_id"] = 9002
        with self.assertRaisesRegex(DecisionEvidenceDenied, "ambiguous duplicate"):
            self.build(data).resolve(DECISION_REF)

    def test_rejects_inactive_or_denied_decisions(self):
        data = snapshot()
        data["active_decision_refs"] = []
        with self.assertRaisesRegex(DecisionEvidenceDenied, "not in the current"):
            self.build(data).resolve(DECISION_REF)
        data = snapshot()
        data["comments"][0]["decision_status"] = "denied"
        with self.assertRaisesRegex(DecisionEvidenceDenied, "not explicitly authorized"):
            self.build(data).resolve(DECISION_REF)

    def test_rejects_policy_drift_and_receipt_binding_mismatch(self):
        data = snapshot()
        data["snapshot"]["policy_revision"] = "policy-r2"
        with self.assertRaisesRegex(DecisionEvidenceDenied, "missing or ambiguous"):
            self.build(data).resolve(DECISION_REF)
        data = snapshot()
        data["comments"][0]["signed_receipt"]["payload"]["authorized"] = False
        with self.assertRaisesRegex(DecisionEvidenceDenied, "does not match"):
            self.build(data).resolve(DECISION_REF)

    def test_rejects_malformed_comment_digest_and_envelope(self):
        data = snapshot()
        data["comments"][0]["body_sha256"] = "not-a-digest"
        with self.assertRaisesRegex(DecisionEvidenceDenied, "body digest"):
            self.build(data).resolve(DECISION_REF)
        data = snapshot()
        data["comments"][0]["signed_receipt"]["key_id"] = ""
        with self.assertRaisesRegex(DecisionEvidenceDenied, "envelope"):
            self.build(data).resolve(DECISION_REF)


if __name__ == "__main__":
    unittest.main()
