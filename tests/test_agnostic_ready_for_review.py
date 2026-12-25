import importlib.util
import unittest
from pathlib import Path

SPEC = importlib.util.spec_from_file_location("ready_for_review", Path(__file__).parents[1] / "scripts/agnostic-ready-for-review.py")
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)

HEAD = "a" * 40
BASE = "b" * 40

def evidence():
    return {
        "schema_version": 1, "provider": "github", "repository": "owner/repo",
        "change": {"number": 12, "url": "https://github.com/owner/repo/pull/12", "state": "open", "draft": True,
                   "base_sha": BASE, "head_sha": HEAD, "title": "Implement feature", "description": "Why and what changed",
                   "diff_present": True, "linked_work_item": True},
        "evidence": {"observed_head_sha": HEAD, "observed_at": "2026-12-25T12:00:00Z",
                     "checks": [{"name": "PR Gate", "state": "success", "required": True}],
                     "tests_passed": True, "description_complete": True, "scope_reviewed": True, "blocking_findings": []},
        "authorization": {"recorded": False, "operation_scope": None}
    }

class ReadyForReviewTests(unittest.TestCase):
    def test_ready_is_recommendation_only(self):
        result = MODULE.evaluate(evidence())
        self.assertEqual(result["verdict"], "ready_for_review")
        self.assertEqual(result["recommended_action"], "mark_ready_for_review")
        self.assertFalse(result["execution_enabled"])

    def test_failed_required_check_blocks(self):
        data = evidence(); data["evidence"]["checks"][0]["state"] = "failure"
        self.assertEqual(MODULE.evaluate(data)["verdict"], "not_ready")

    def test_pending_required_check_waits(self):
        data = evidence(); data["evidence"]["checks"][0]["state"] = "pending"
        self.assertEqual(MODULE.evaluate(data)["verdict"], "waiting")

    def test_stale_head_rejected(self):
        data = evidence(); data["evidence"]["observed_head_sha"] = "c" * 40
        with self.assertRaises(MODULE.EvidenceError): MODULE.evaluate(data)

    def test_missing_diff_blocks(self):
        data = evidence(); data["change"]["diff_present"] = False
        self.assertEqual(MODULE.evaluate(data)["verdict"], "not_ready")

    def test_blocking_finding_blocks(self):
        data = evidence(); data["evidence"]["blocking_findings"] = ["security review unresolved"]
        self.assertEqual(MODULE.evaluate(data)["verdict"], "not_ready")

    def test_skipped_required_check_is_not_a_pass(self):
        data = evidence(); data["evidence"]["checks"][0]["state"] = "skipped"
        self.assertEqual(MODULE.evaluate(data)["verdict"], "waiting")

    def test_boolean_schema_version_rejected(self):
        data = evidence(); data["schema_version"] = True
        with self.assertRaises(MODULE.EvidenceError): MODULE.evaluate(data)

    def test_timezone_required(self):
        data = evidence(); data["evidence"]["observed_at"] = "2026-12-25T12:00:00"
        with self.assertRaises(MODULE.EvidenceError): MODULE.evaluate(data)

    def test_non_draft_excluded(self):
        data = evidence(); data["change"]["draft"] = False
        self.assertEqual(MODULE.evaluate(data)["verdict"], "excluded")

    def test_closed_change_excluded(self):
        data = evidence(); data["change"]["state"] = "closed"
        self.assertEqual(MODULE.evaluate(data)["verdict"], "excluded")

if __name__ == "__main__":
    unittest.main()
