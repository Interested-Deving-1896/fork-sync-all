import json
import subprocess
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "check-osp-ci-summary.sh"


class CommitLifecycleSummaryTests(unittest.TestCase):
    def run_summary(self, records, mode):
        with tempfile.NamedTemporaryFile("w", encoding="utf-8", suffix=".json", delete=False) as stream:
            json.dump(records, stream)
            path = stream.name
        try:
            return subprocess.run(
                ["bash", str(SCRIPT), path, mode],
                check=True, capture_output=True, text=True,
            ).stdout.strip()
        finally:
            Path(path).unlink(missing_ok=True)

    def test_count_includes_all_non_green_records(self):
        records = [
            {"repo": "a", "classification": "failure"},
            {"repo": "b", "classification": "pending"},
            {"repo": "*", "classification": "incomplete"},
        ]
        self.assertEqual(self.run_summary(records, "--count"), "3")

    def test_failure_count_excludes_pending_and_scope_sentinels(self):
        records = [
            {"repo": "a", "classification": "failure"},
            {"repo": "b", "classification": "pending"},
            {"repo": "*", "classification": "incomplete"},
        ]
        self.assertEqual(self.run_summary(records, "--failure-count"), "1")

    def test_repos_contains_only_actionable_failures(self):
        records = [
            {"repo": "repo-a", "classification": "failure"},
            {"repo": "repo-b", "classification": "pending"},
            {"repo": "*", "classification": "incomplete"},
        ]
        self.assertEqual(self.run_summary(records, "--repos"), "repo-a")

    def test_legacy_records_remain_actionable_failures(self):
        records = [{"repo": "legacy-repo", "failures": ["tests"]}]
        self.assertEqual(self.run_summary(records, "--failure-count"), "1")
        self.assertEqual(self.run_summary(records, "--repos"), "legacy-repo")


if __name__ == "__main__":
    unittest.main()
