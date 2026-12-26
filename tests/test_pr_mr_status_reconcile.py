import unittest
from pr_mr_status_reconcile import reconcile

SHA = "a" * 40
BASE = "b" * 40

def sample(**overrides):
    value = {
        "schema_version": "1.0.0", "repository_id": "github:repo:42", "request_id": "github:pr:7",
        "head_sha": SHA, "base_sha": BASE, "checks": "passed", "review": "none_requested",
        "lifecycle": "draft", "mergeability": "blocked_by_draft",
        "policy": {"state": "unknown"},
        "evidence": {"complete": True, "fresh": True, "observed_at": "2026-12-25T00:00:00Z", "head_sha": SHA, "base_sha": BASE, "sources": ["fixture"]}
    }
    value.update(overrides)
    return value

class StatusTruthfulnessTests(unittest.TestCase):
    def test_green_checks_do_not_override_draft(self):
        result = reconcile(sample())
        self.assertEqual(result["dimensions"]["checks"], "passed")
        self.assertEqual(result["overall_disposition"], "draft")
        self.assertFalse(result["may_merge"])
        self.assertTrue(result["checks_passed_is_check_only"])

    def test_no_review_requested_is_not_approval(self):
        result = reconcile(sample(lifecycle="ready_for_review", review="none_requested"))
        self.assertEqual(result["overall_disposition"], "awaiting_review")

    def test_checks_failure_blocks(self):
        result = reconcile(sample(lifecycle="ready_for_review", checks="failed", review="approved"))
        self.assertEqual(result["overall_disposition"], "checks_blocked")

    def test_stale_revision_is_partial(self):
        evidence = dict(sample()["evidence"], head_sha="c" * 40)
        result = reconcile(sample(lifecycle="ready_for_review", review="approved", policy={"state":"satisfied"}, mergeability="mergeable", evidence=evidence))
        self.assertEqual(result["overall_disposition"], "partial")
        self.assertIn("revision_mismatch", result["reasons"])

    def test_unknown_policy_never_becomes_ready(self):
        result = reconcile(sample(lifecycle="ready_for_review", review="approved", mergeability="mergeable"))
        self.assertEqual(result["overall_disposition"], "policy_unknown")

    def test_merge_ready_requires_every_dimension(self):
        result = reconcile(sample(lifecycle="ready_for_review", review="approved", policy={"state":"satisfied"}, mergeability="mergeable"))
        self.assertEqual(result["overall_disposition"], "merge_ready")
        self.assertTrue(result["may_merge"])

    def test_missing_field_rejected(self):
        value = sample()
        del value["review"]
        with self.assertRaises(ValueError): reconcile(value)

if __name__ == "__main__":
    unittest.main()
