import unittest
from unittest import mock

from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

MODULE_PATH = Path(__file__).parents[1] / ".github" / "scripts" / "pr-lifecycle-audit.py"
SPEC = spec_from_file_location("pr_lifecycle_audit", MODULE_PATH)
AUDIT = module_from_spec(SPEC)
SPEC.loader.exec_module(AUDIT)


class CheckStateTests(unittest.TestCase):
    def test_live_audit_is_not_triggered_by_untrusted_pull_request_code(self):
        workflow = (
            Path(__file__).parents[1]
            / ".github"
            / "workflows"
            / "pr-lifecycle-auditor.yml"
        ).read_text(encoding="utf-8")
        self.assertIn("  schedule:", workflow)
        self.assertIn("  workflow_dispatch:", workflow)
        self.assertNotIn("pull_request:", workflow)
        self.assertIn("if: ${{ github.ref == 'refs/heads/main' }}", workflow)
        self.assertIn("ref: main", workflow)

    def test_no_checks_is_unknown(self):
        self.assertEqual(AUDIT.check_state([]), "unknown")

    def test_pagination_accepts_bare_list_response(self):
        with mock.patch.object(AUDIT, "api_get", return_value=[{"id": 1}]):
            self.assertEqual(AUDIT.paginated("/test", "items"), [{"id": 1}])

    def test_pagination_fails_closed_on_malformed_payload(self):
        for payload in ({"message": "unexpected"}, {"check_runs": {"wrong": "shape"}}, None):
            with self.subTest(payload=payload):
                with mock.patch.object(AUDIT, "api_get", return_value=payload):
                    with self.assertRaises(AUDIT.ApiError):
                        AUDIT.paginated("/test", "check_runs")

    def test_pagination_follows_full_page(self):
        first = [{"id": n} for n in range(100)]
        second = [{"id": 100}]
        with mock.patch.object(AUDIT, "api_get", side_effect=[first, second]) as api_get:
            result = AUDIT.paginated("/test", "items")
        self.assertEqual(len(result), 101)
        self.assertEqual(result[-1], {"id": 100})
        self.assertEqual(api_get.call_count, 2)

    def test_legacy_statuses_normalize_and_latest_context_wins(self):
        normalized = AUDIT.legacy_status_checks([
            {"context": "build", "state": "failure", "created_at": "2026-10-20T11:00:00Z"},
            {"context": "build", "state": "success", "created_at": "2026-10-20T12:00:00Z"},
            {"context": "lint", "state": "pending", "created_at": "2026-10-20T12:00:00Z"},
        ])
        self.assertEqual(len(normalized), 2)
        self.assertEqual(AUDIT.check_state(normalized), "running")
        build = next(item for item in normalized if item["name"] == "build")
        self.assertEqual(build["conclusion"], "success")

    def test_in_progress_check_is_running(self):
        self.assertEqual(AUDIT.check_state([{"status": "in_progress"}]), "running")

    def test_failure_blocks(self):
        self.assertEqual(AUDIT.check_state([{"status": "completed", "conclusion": "failure"}]), "failed")

    def test_skipped_and_success_are_completed_not_failed(self):
        self.assertEqual(
            AUDIT.check_state([
                {"status": "completed", "conclusion": "success"},
                {"status": "completed", "conclusion": "skipped"},
            ]),
            "completed",
        )

    def test_draft_with_completed_checks_remains_draft(self):
        status, _ = AUDIT.classify({"draft": True, "mergeable": True}, [
            {"status": "completed", "conclusion": "success"}
        ], ("CURRENT", "fixture"))
        self.assertEqual(status, "DRAFT — REVIEW STATE NOT SET")


    def test_conflict_takes_priority_over_running_checks(self):
        status, _ = AUDIT.classify(
            {"draft": False, "mergeable": False},
            [{"status": "in_progress"}],
            ("CURRENT", "fixture"),
        )
        self.assertEqual(status, "BLOCKED")

    def test_behind_branch_is_stale(self):
        status, _ = AUDIT.classify(
            {"draft": False, "mergeable": True, "mergeable_state": "behind"},
            [{"status": "completed", "conclusion": "success"}],
            ("STALE", "fixture"),
        )
        self.assertEqual(status, "STALE")

    def test_completed_checks_are_not_called_merge_ready(self):
        status, _ = AUDIT.classify({"draft": False, "mergeable": True}, [
            {"status": "completed", "conclusion": "success"}
        ], ("CURRENT", "fixture"))
        self.assertEqual(status, "REVIEW REQUIRED")

    def test_conflict_blocks(self):
        status, _ = AUDIT.classify({"draft": False, "mergeable": False}, [
            {"status": "completed", "conclusion": "success"}
        ], ("CURRENT", "fixture"))
        self.assertEqual(status, "BLOCKED")


class CompareEvidenceTests(unittest.TestCase):
    def make_compare(self, status="ahead", ahead=2, behind=0, total=2, commits=None):
        return {
            "status": status,
            "ahead_by": ahead,
            "behind_by": behind,
            "total_commits": total,
            "base_commit": {"sha": "a" * 40},
            "head_commit": {"sha": "b" * 40},
            "merge_base_commit": {"sha": "c" * 40},
            "commits": commits if commits is not None else [{"sha": str(i)} for i in range(total)],
        }

    def pr(self):
        return {"base": {"sha": "a" * 40}, "head": {"sha": "b" * 40}}

    def test_exact_ahead_compare_is_current(self):
        with mock.patch.object(AUDIT, "api_get", return_value=self.make_compare()):
            self.assertEqual(AUDIT.compare_evidence(self.pr())[0], "CURRENT")

    def test_clean_but_behind_is_stale(self):
        with mock.patch.object(AUDIT, "api_get", return_value=self.make_compare("behind", 0, 3, 0, [])):
            self.assertEqual(AUDIT.compare_evidence(self.pr())[0], "STALE")

    def test_diverged_requires_manual_review(self):
        with mock.patch.object(AUDIT, "api_get", return_value=self.make_compare("diverged", 2, 1, 2)):
            self.assertEqual(AUDIT.compare_evidence(self.pr())[0], "MANUAL REVIEW")

    def test_truncated_commit_inventory_is_unknown(self):
        with mock.patch.object(AUDIT, "api_get", return_value=self.make_compare("ahead", 150, 0, 150, [{"sha": "one"}])):
            self.assertEqual(AUDIT.compare_evidence(self.pr())[0], "UNKNOWN")

    def test_missing_merge_base_is_manual_review(self):
        payload = self.make_compare()
        payload["merge_base_commit"] = None
        with mock.patch.object(AUDIT, "api_get", return_value=payload):
            self.assertEqual(AUDIT.compare_evidence(self.pr())[0], "MANUAL REVIEW")

    def test_mismatched_base_sha_is_unknown(self):
        payload = self.make_compare()
        payload["base_commit"]["sha"] = "d" * 40
        with mock.patch.object(AUDIT, "api_get", return_value=payload):
            self.assertEqual(AUDIT.compare_evidence(self.pr())[0], "UNKNOWN")


if __name__ == "__main__":
    unittest.main()
