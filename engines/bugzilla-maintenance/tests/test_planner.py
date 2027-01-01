import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from planner import plan


class PlannerTests(unittest.TestCase):
    def setUp(self):
        self.policy = json.loads((ROOT / "policy.example.json").read_text())
        self.reports = [
            {"id": 1, "status": "WAITINGFORINFO", "last_change_days": 31,
             "summary": "Panel unavailable", "duplicate_count": 0},
            {"id": 2, "status": "UNCONFIRMED", "last_change_days": 1,
             "summary": "Crash after login [wish]", "duplicate_count": 10}
        ]

    def test_explanatory_recommendations_are_never_executed(self):
        result = plan(self.reports, self.policy)
        self.assertFalse(result["executed"])
        self.assertEqual(len(result["recommendations"]), 4)
        self.assertTrue(all(not item["executed"] for item in result["recommendations"]))
        self.assertTrue(all(item["disposition"] == "human_review_required"
                            for item in result["recommendations"]))

    def test_missing_report_id_is_ignored(self):
        self.assertEqual(plan([{"summary": "crash"}], self.policy)["recommendations"], [])

    def test_enabled_policy_is_rejected(self):
        self.policy["enabled"] = True
        with self.assertRaises(ValueError):
            plan(self.reports, self.policy)

    def test_remote_writes_are_rejected(self):
        self.policy["mutation_policy"]["allow_remote_writes"] = True
        with self.assertRaises(ValueError):
            plan(self.reports, self.policy)

    def test_human_approval_cannot_be_disabled(self):
        self.policy["mutation_policy"]["require_human_approval"] = False
        with self.assertRaises(ValueError):
            plan(self.reports, self.policy)


if __name__ == "__main__":
    unittest.main()
