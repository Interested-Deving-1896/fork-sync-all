import unittest
from datetime import datetime, timezone

from fsa_assurance.verification import assess_verification


class VerificationAssessmentTests(unittest.TestCase):
    def setUp(self):
        self.now = datetime(2026, 12, 1, 20, 0, tzinfo=timezone.utc)
        self.document = {
            "operation_id": "op-123",
            "plan_digest": "a" * 64,
            "provider": "github",
            "instance": "github.com",
            "target": "repo:owner/name",
            "observations": [{
                "check_id": "readback-1",
                "status": "success",
                "source_kind": "independent_readback",
                "observed_at": "2026-12-01T19:59:00Z",
                "fresh_until": "2026-12-01T20:05:00Z",
                "evidence_ref": "evidence://readback/1",
                "collector": "github-readonly-observer",
                "source_revision": "b" * 40,
                "expected_state": "present",
                "observed_state": "present",
                "redacted": True,
            }],
        }

    def assess(self, document=None):
        return assess_verification(
            document or self.document,
            expected_operation_id="op-123",
            expected_plan_digest="a" * 64,
            expected_provider="github",
            expected_instance="github.com",
            expected_target="repo:owner/name",
            now=self.now,
        )

    def test_fresh_independent_readback_verifies_but_never_authorizes(self):
        result = self.assess()
        self.assertEqual(result["verification_state"], "verified")
        self.assertTrue(result["verified"])
        self.assertFalse(result["protected_action_permitted"])

    def test_writer_acknowledgement_is_not_independent_verification(self):
        doc = dict(self.document)
        doc["observations"] = [dict(self.document["observations"][0],
                                    source_kind="writer_reported")]
        result = self.assess(doc)
        self.assertFalse(result["verified"])
        self.assertIn("writer_report_is_not_independent:readback-1", result["blockers"])

    def test_skipped_check_blocks(self):
        doc = dict(self.document)
        doc["observations"] = [dict(self.document["observations"][0], status="skipped")]
        self.assertFalse(self.assess(doc)["verified"])

    def test_wrong_target_blocks(self):
        doc = dict(self.document, target="repo:other/name")
        self.assertIn("scope_mismatch_target", self.assess(doc)["blockers"])

    def test_expired_evidence_blocks(self):
        doc = dict(self.document)
        doc["observations"] = [dict(self.document["observations"][0],
                                    fresh_until="2026-12-01T19:59:30Z")]
        self.assertIn("stale_or_invalid_freshness:readback-1", self.assess(doc)["blockers"])

    def test_duplicate_observation_blocks(self):
        doc = dict(self.document, observations=self.document["observations"] * 2)
        self.assertIn("duplicate_check_id:readback-1", self.assess(doc)["blockers"])

    def test_unredacted_evidence_blocks(self):
        doc = dict(self.document)
        doc["observations"] = [dict(self.document["observations"][0], redacted=False)]
        self.assertIn("unredacted_observation:readback-1", self.assess(doc)["blockers"])

    def test_unknown_source_kind_blocks(self):
        doc = dict(self.document)
        doc["observations"] = [dict(self.document["observations"][0],
                                    source_kind="invented_source")]
        self.assertIn("unknown_source_kind:readback-1", self.assess(doc)["blockers"])

    def test_non_string_status_fails_closed(self):
        doc = dict(self.document)
        doc["observations"] = [dict(self.document["observations"][0], status=["success"])]
        result = self.assess(doc)
        self.assertFalse(result["verified"])
        self.assertIn("unknown_status:readback-1", result["blockers"])

    def test_non_string_source_kind_fails_closed(self):
        doc = dict(self.document)
        doc["observations"] = [dict(self.document["observations"][0], source_kind=["independent_readback"])]
        result = self.assess(doc)
        self.assertFalse(result["verified"])
        self.assertIn("unknown_source_kind:readback-1", result["blockers"])

    def test_missing_provenance_blocks(self):
        doc = dict(self.document)
        observation = dict(self.document["observations"][0])
        observation.pop("evidence_ref")
        observation.pop("collector")
        doc["observations"] = [observation]
        result = self.assess(doc)
        self.assertIn("missing_evidence_ref:readback-1", result["blockers"])
        self.assertIn("missing_collector:readback-1", result["blockers"])


if __name__ == "__main__":
    unittest.main()
