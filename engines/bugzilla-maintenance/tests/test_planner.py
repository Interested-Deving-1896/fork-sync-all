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
        self.reports = json.loads((ROOT / "fixtures/reports.example.json").read_text())

    def test_expected_kde_style_signals_are_proposal_only(self):
        result = plan(self.reports, self.policy)
        self.assertFalse(result["executed"])
        self.assertEqual(len(result["recommendations"]), 5)
        self.assertEqual(
            {item["rule_id"] for item in result["recommendations"]},
            {
                "bugzilla.needsinfo.reminder_due",
                "bugzilla.needsinfo.unanswered_after_reminder",
                "bugzilla.title.crash_signal",
                "bugzilla.title.wishlist_signal",
                "bugzilla.duplicates.priority_signal"
            }
        )
        self.assertTrue(all(item["executed"] is False for item in result["recommendations"]))
        self.assertTrue(all(item["disposition"] == "human_review_required"
                            for item in result["recommendations"]))

    def test_legacy_needsinfo_is_ignored(self):
        report = {"id": 8, "status": "NEEDSINFO", "status_changed_days": 500,
                  "last_comment_days": 500, "last_comment_by_bot": False}
        self.assertEqual(plan([report], self.policy)["recommendations"], [])

    def test_manual_priority_change_is_not_overridden(self):
        report = {"id": 9, "status": "UNCONFIRMED", "last_change_hours": 1,
                  "comments_count": 8, "verified_duplicate_count": 10,
                  "last_priority_change_by_human": True}
        self.assertEqual(plan([report], self.policy)["recommendations"], [])

    def test_unknown_priority_history_fails_closed(self):
        report = {"id": 10, "status": "UNCONFIRMED", "last_change_hours": 1,
                  "comments_count": 8, "verified_duplicate_count": 10}
        self.assertEqual(plan([report], self.policy)["recommendations"], [])

    def test_krita_exclusion_is_respected(self):
        report = {"id": 11, "product": "krita", "status": "UNCONFIRMED",
                  "last_change_hours": 1, "comments_count": 0,
                  "summary": "crash wishlist"}
        self.assertEqual(plan([report], self.policy)["recommendations"], [])


    def test_almost_eol_version_is_only_a_nudge_suggestion(self):
        self.policy["support_matrix"].update({
            "product": "plasma-desktop",
            "oldest_supported_version": "6.6",
            "almost_eol_version": "6.5"
        })
        report = {"id": 20, "product": "plasma-desktop", "version": "6.5"}
        result = plan([report], self.policy)["recommendations"]
        self.assertEqual(result[0]["suggestion"], "review_upgrade_nudge")
        self.assertFalse(result[0]["executed"])

    def test_unsupported_version_is_only_a_review_suggestion(self):
        self.policy["support_matrix"].update({
            "product": "plasma-desktop",
            "oldest_supported_version": "6.6"
        })
        report = {"id": 21, "product": "plasma-desktop", "version": "6.4"}
        result = plan([report], self.policy)["recommendations"]
        self.assertEqual(result[0]["suggestion"], "review_unsupported_version_closure")

    def test_protected_version_is_never_flagged(self):
        self.policy["support_matrix"].update({
            "product": "plasma-desktop",
            "oldest_supported_version": "6.6",
            "protected_versions": ["git-master"]
        })
        report = {"id": 22, "product": "plasma-desktop", "version": "git-master"}
        self.assertEqual(plan([report], self.policy)["recommendations"], [])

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
