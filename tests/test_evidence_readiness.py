import unittest
from datetime import datetime, timezone

from fsa_assurance.evidence import assess_readiness

COMMIT = "a" * 40
NOW = datetime(2026, 12, 1, 12, 0, tzinfo=timezone.utc)


def fixture(status="success"):
    return {
        "subject": {
            "repository": "owner/repo",
            "commit_sha": COMMIT,
            "target": "staging",
            "environment": "ci",
            "policy_revision": "policy-7",
        },
        "required_checks": [
            {"check_id": "unit", "applicability": "required"},
            {
                "check_id": "arm64",
                "applicability": "not_applicable",
                "applicability_rule": "arch-matrix-v1",
                "reason": "No ARM64 code changed",
            },
        ],
        "observations": [
            {
                "check_id": "unit",
                "status": status,
                "commit_sha": COMMIT,
                "observed_at": "2026-12-01T11:00:00Z",
                "fresh_until": "2026-12-01T13:00:00Z",
                "source": "https://github.com/owner/repo/actions/runs/123",
                "target": "staging",
                "environment": "ci",
                "policy_revision": "policy-7",
                "redacted": True,
            }
        ],
    }


class EvidenceReadinessTests(unittest.TestCase):
    def assess(self, document):
        return assess_readiness(
            document,
            expected_commit=COMMIT,
            now=NOW,
            expected_target="staging",
            expected_environment="ci",
            expected_policy_revision="policy-7",
        )

    def test_fresh_successful_required_check_is_ready_but_not_authorizing(self):
        result = self.assess(fixture())
        self.assertEqual(result["readiness"], "ready")
        self.assertFalse(result["protected_action_permitted"])
        self.assertEqual(result["authorization_authority"], "global-authorization-gate-1011")

    def test_skipped_required_check_blocks(self):
        result = self.assess(fixture("skipped"))
        self.assertEqual(result["readiness"], "blocked")
        self.assertIn("check_skipped:unit", result["blockers"])

    def test_wrong_commit_blocks(self):
        document = fixture()
        document["observations"][0]["commit_sha"] = "b" * 40
        result = self.assess(document)
        self.assertIn("observation_commit_mismatch:unit", result["blockers"])

    def test_expired_evidence_blocks(self):
        document = fixture()
        document["observations"][0]["fresh_until"] = "2026-12-01T11:59:59Z"
        result = self.assess(document)
        self.assertIn("stale_evidence:unit", result["blockers"])

    def test_unredacted_evidence_blocks(self):
        document = fixture()
        document["observations"][0]["redacted"] = False
        result = self.assess(document)
        self.assertIn("evidence_not_redacted:unit", result["blockers"])

    def test_not_applicable_without_rule_and_reason_blocks(self):
        document = fixture()
        document["required_checks"][1].pop("reason")
        result = self.assess(document)
        self.assertIn("unjustified_not_applicable:arm64", result["blockers"])

    def test_duplicate_observation_blocks(self):
        document = fixture()
        document["observations"].append(dict(document["observations"][0]))
        result = self.assess(document)
        self.assertIn("duplicate_observation:unit", result["blockers"])

    def test_target_and_policy_mismatch_block(self):
        document = fixture()
        document["observations"][0]["target"] = "production"
        result = self.assess(document)
        self.assertIn("observation_target_mismatch:unit", result["blockers"])

    def test_missing_observation_blocks(self):
        document = fixture()
        document["observations"] = []
        result = self.assess(document)
        self.assertIn("missing_observation:unit", result["blockers"])

    def test_inverted_freshness_window_blocks(self):
        document = fixture()
        document["observations"][0]["fresh_until"] = "2026-12-01T10:00:00Z"
        result = self.assess(document)
        self.assertIn("invalid_freshness_window:unit", result["blockers"])

    def test_malformed_status_fails_closed_without_exception(self):
        document = fixture()
        document["observations"][0]["status"] = ["success"]
        result = self.assess(document)
        self.assertIn("check_invalid_status:unit", result["blockers"])


if __name__ == "__main__":
    unittest.main()
