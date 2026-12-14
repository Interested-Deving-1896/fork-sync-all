import copy
import unittest

from scripts.merge_readiness_verdict import AssessmentError, evaluate

SHA = "a" * 40
NOW = "2026-12-13T02:00:00Z"

def sample():
    return {
        "schema_version": 1, "assessment_id": "sample-batch", "evaluated_at": NOW,
        "coverage": {"complete": True, "inspected_sources": ["fixture"], "uninspected_sources": [], "limitations": []},
        "pull_requests": [{
            "repository": "owner/repo", "number": 7, "url": "https://github.com/owner/repo/pull/7",
            "state": "open", "draft": False,
            "base": {"ref": "main", "sha": "b" * 40}, "head": {"ref": "feature", "sha": SHA},
            "mergeability": {"state": "mergeable", "observed_head_sha": SHA, "observed_at": "2026-12-13T01:59:00Z", "evidence_ref": "fixture:mergeability"},
            "checks": {"coverage_complete": True, "head_sha": SHA, "items": [
                {"name": "CI Required", "status": "success", "required": True, "head_sha": SHA,
                 "observed_at": "2026-12-13T01:59:00Z", "evidence_ref": "fixture:ci"}]},
            "reviews": {"coverage_complete": True, "required_approvals": 1, "approvals": 1, "changes_requested": False,
                        "unresolved_threads": 0, "observed_head_sha": SHA, "observed_at": "2026-12-13T01:59:00Z", "evidence_ref": "fixture:reviews"},
            "policy": {"status": "satisfied", "observed_at": "2026-12-13T01:59:00Z", "evidence_ref": "fixture:rules"},
            "dependency_blockers": []
        }]
    }

class MergeReadinessVerdictTests(unittest.TestCase):
    def verdict(self, data=None):
        return evaluate(data or sample())["pull_requests"][0]["verdict"]

    def test_complete_fresh_exact_scope_evidence_is_review_ready(self):
        self.assertEqual(self.verdict(), "ready_for_merge_review")

    def test_draft_is_never_merge_ready(self):
        data = sample(); data["pull_requests"][0]["draft"] = True
        self.assertEqual(self.verdict(data), "draft")

    def test_failed_required_check_blocks(self):
        data = sample(); data["pull_requests"][0]["checks"]["items"][0]["status"] = "failure"
        self.assertEqual(self.verdict(data), "blocked")

    def test_skipped_required_check_is_not_a_pass(self):
        data = sample(); data["pull_requests"][0]["checks"]["items"][0]["status"] = "skipped"
        self.assertEqual(self.verdict(data), "not_ready")

    def test_stale_check_is_indeterminate(self):
        data = sample(); data["pull_requests"][0]["checks"]["items"][0]["observed_at"] = "2026-12-10T00:00:00Z"
        self.assertEqual(self.verdict(data), "indeterminate")

    def test_head_mismatch_is_indeterminate(self):
        data = sample(); data["pull_requests"][0]["checks"]["head_sha"] = "c" * 40
        self.assertEqual(self.verdict(data), "indeterminate")

    def test_unknown_approval_policy_is_indeterminate(self):
        data = sample(); data["pull_requests"][0]["reviews"]["required_approvals"] = None
        self.assertEqual(self.verdict(data), "indeterminate")

    def test_changes_requested_blocks(self):
        data = sample(); data["pull_requests"][0]["reviews"]["changes_requested"] = True
        self.assertEqual(self.verdict(data), "blocked")

    def test_unresolved_threads_block(self):
        data = sample(); data["pull_requests"][0]["reviews"]["unresolved_threads"] = 2
        self.assertEqual(self.verdict(data), "blocked")

    def test_incomplete_batch_coverage_is_indeterminate(self):
        data = sample(); data["coverage"]["complete"] = False
        self.assertEqual(self.verdict(data), "indeterminate")

    def test_dependency_blocker_is_scoped_to_its_pr(self):
        data = sample(); second = copy.deepcopy(data["pull_requests"][0])
        second["number"] = 8; second["dependency_blockers"] = ["requires PR #7"]
        data["pull_requests"].append(second)
        report = evaluate(data)
        self.assertEqual([p["verdict"] for p in report["pull_requests"]], ["ready_for_merge_review", "blocked"])

    def test_contradictory_complete_coverage_is_rejected(self):
        data = sample()
        data["coverage"]["uninspected_sources"] = ["unread-source"]
        with self.assertRaises(AssessmentError):
            evaluate(data)

    def test_duplicate_identity_is_rejected(self):
        data = sample(); data["pull_requests"].append(copy.deepcopy(data["pull_requests"][0]))
        with self.assertRaises(AssessmentError): evaluate(data)

    def test_missing_policy_provenance_is_indeterminate(self):
        data = sample()
        data["pull_requests"][0]["policy"].pop("evidence_ref")
        self.assertEqual(self.verdict(data), "indeterminate")

    def test_missing_review_timestamp_is_indeterminate(self):
        data = sample()
        data["pull_requests"][0]["reviews"].pop("observed_at")
        self.assertEqual(self.verdict(data), "indeterminate")

    def test_review_inventory_for_an_older_head_is_indeterminate(self):
        data = sample()
        data["pull_requests"][0]["reviews"]["observed_head_sha"] = "c" * 40
        self.assertEqual(self.verdict(data), "indeterminate")

    def test_missing_per_check_head_sha_is_indeterminate(self):
        data = sample()
        data["pull_requests"][0]["checks"]["items"][0].pop("head_sha")
        self.assertEqual(self.verdict(data), "indeterminate")

    def test_malformed_nested_evidence_is_a_domain_error(self):
        data = sample()
        data["pull_requests"][0]["checks"] = []
        with self.assertRaises(AssessmentError):
            evaluate(data)

    def test_invalid_approval_count_is_a_domain_error(self):
        data = sample()
        data["pull_requests"][0]["reviews"]["approvals"] = "one"
        with self.assertRaises(AssessmentError):
            evaluate(data)

    def test_unknown_mergeability_never_passes(self):
        data = sample(); data["pull_requests"][0]["mergeability"]["state"] = "unknown"
        self.assertEqual(self.verdict(data), "indeterminate")

    def test_report_is_deterministic_and_non_authorizing(self):
        first, second = evaluate(sample()), evaluate(sample())
        self.assertEqual(first["sha256"], second["sha256"])
        self.assertFalse(first["authorization_granted"])
        self.assertFalse(first["merge_performed"])

if __name__ == "__main__":
    unittest.main()
