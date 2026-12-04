import unittest
from datetime import datetime, timezone

from fsa_assurance.enforcement import assess_enforcement


class EnforcementAssessmentTests(unittest.TestCase):
    def setUp(self):
        self.now = datetime(2026, 12, 1, 20, 0, tzinfo=timezone.utc)
        self.document = {
            "subject": {
                "provider": "github",
                "instance": "github.com",
                "resource": "repo:owner/name",
                "action": "workflow:deploy",
            },
            "source_revision": "a" * 40,
            "policy_revision": "policy-v3",
            "authorization_authority": "global-authorization-gate-1011",
            "protected_action_permitted": False,
            "redacted": True,
            "writer_coverage": [{
                "writer_id": "github-actions-dispatch",
                "owner": "fsa-workflow-adapter",
                "coverage_state": "verified_guard",
                "evidence_refs": ["evidence://guard/1"],
                "guard_revision": "a" * 40,
                "evidence_observed_at": "2026-12-01T19:59:00Z",
                "evidence_fresh_until": "2026-12-01T20:05:00Z",
            }],
        }

    def assess(self, document=None, **overrides):
        expected = {
            "expected_provider": "github",
            "expected_instance": "github.com",
            "expected_resource": "repo:owner/name",
            "expected_action": "workflow:deploy",
            "expected_source_revision": "a" * 40,
            "expected_policy_revision": "policy-v3",
            "expected_writer_ids": ["github-actions-dispatch"],
            "now": self.now,
        }
        expected.update(overrides)
        return assess_enforcement(document or self.document, **expected)

    def test_complete_fresh_writer_coverage_is_ready_but_never_authorizes(self):
        result = self.assess()
        self.assertEqual(
            result["enforcement_state"],
            "ready_for_separately_authorized_activation",
        )
        self.assertFalse(result["protected_action_permitted"])

    def test_missing_writer_coverage_is_unknown(self):
        doc = dict(self.document, writer_coverage=[])
        result = self.assess(doc)
        self.assertEqual(result["enforcement_state"], "unknown")
        self.assertIn("missing_writer_coverage:github-actions-dispatch", result["blockers"])

    def test_unguarded_writer_blocks(self):
        doc = dict(self.document)
        doc["writer_coverage"] = [dict(
            self.document["writer_coverage"][0], coverage_state="unguarded"
        )]
        self.assertEqual(self.assess(doc)["enforcement_state"], "blocked")

    def test_unverified_guard_blocks(self):
        doc = dict(self.document)
        doc["writer_coverage"] = [dict(
            self.document["writer_coverage"][0], coverage_state="unverified_guard"
        )]
        self.assertEqual(self.assess(doc)["enforcement_state"], "blocked")

    def test_stale_guard_evidence_blocks(self):
        doc = dict(self.document)
        doc["writer_coverage"] = [dict(
            self.document["writer_coverage"][0],
            evidence_fresh_until="2026-12-01T19:59:30Z",
        )]
        result = self.assess(doc)
        self.assertEqual(result["enforcement_state"], "blocked")
        self.assertIn("stale_guard_evidence:github-actions-dispatch", result["blockers"])

    def test_guard_revision_must_match_source_revision(self):
        doc = dict(self.document)
        doc["writer_coverage"] = [dict(
            self.document["writer_coverage"][0], guard_revision="b" * 40
        )]
        self.assertEqual(self.assess(doc)["enforcement_state"], "unknown")

    def test_scope_mismatch_is_unknown(self):
        doc = dict(self.document)
        doc["subject"] = dict(self.document["subject"], resource="repo:other/name")
        result = self.assess(doc)
        self.assertEqual(result["enforcement_state"], "unknown")
        self.assertIn("scope_mismatch_resource", result["blockers"])

    def test_duplicate_writer_ids_are_rejected(self):
        doc = dict(self.document)
        doc["writer_coverage"] = (
            self.document["writer_coverage"] * 2
        )
        self.assertEqual(self.assess(doc)["enforcement_state"], "unknown")

    def test_not_applicable_requires_rule_and_reason(self):
        doc = dict(self.document)
        doc["writer_coverage"] = [dict(
            self.document["writer_coverage"][0],
            coverage_state="not_applicable",
        )]
        self.assertEqual(self.assess(doc)["enforcement_state"], "unknown")

    def test_wrong_authorization_authority_is_rejected(self):
        doc = dict(self.document, authorization_authority="another-gate")
        result = self.assess(doc)
        self.assertEqual(result["enforcement_state"], "unknown")
        self.assertIn("invalid_authorization_authority", result["blockers"])

    def test_unredacted_assessment_is_rejected(self):
        doc = dict(self.document, redacted=False)
        result = self.assess(doc)
        self.assertEqual(result["enforcement_state"], "unknown")
        self.assertIn("unredacted_assessment", result["blockers"])

    def test_input_assessment_cannot_grant_permission(self):
        doc = dict(self.document, protected_action_permitted=True)
        result = self.assess(doc)
        self.assertEqual(result["enforcement_state"], "unknown")
        self.assertIn("assessment_must_not_grant_permission", result["blockers"])

    def test_expected_inventory_must_be_complete(self):
        result = self.assess(expected_writer_ids=[
            "github-actions-dispatch", "gitlab-pipeline-trigger"
        ])
        self.assertEqual(result["enforcement_state"], "unknown")
        self.assertIn(
            "missing_writer_coverage:gitlab-pipeline-trigger",
            result["blockers"],
        )

    def test_malformed_expected_writer_inventory_fails_closed(self):
        result = self.assess(expected_writer_ids=[["not", "hashable"]])
        self.assertEqual(result["enforcement_state"], "unknown")
        self.assertIn("invalid_expected_writer_id", result["blockers"])


if __name__ == "__main__":
    unittest.main()
