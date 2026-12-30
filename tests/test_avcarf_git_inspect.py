from __future__ import annotations

import subprocess
import tempfile
import unittest
from pathlib import Path

from scripts.avcarf_git_inspect import InspectionError, inspect_repository


def git(path: Path, *args: str) -> str:
    result = subprocess.run(
        ["git", "-C", str(path), *args], check=True,
        capture_output=True, text=True,
    )
    return result.stdout.strip()


class ReadOnlyGitInspectorTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.repo = Path(self.temp.name) / "repo"
        self.repo.mkdir()
        git(self.repo, "init", "-q")
        git(self.repo, "config", "user.name", "AVCARF test")
        git(self.repo, "config", "user.email", "avcarf-test@example.invalid")
        (self.repo / "base.txt").write_text("base\n", encoding="utf-8")
        git(self.repo, "add", "base.txt")
        git(self.repo, "commit", "-qm", "base")
        self.base = git(self.repo, "rev-parse", "HEAD")

    def tearDown(self):
        self.temp.cleanup()

    def commit_file(self, name: str, value: str, message: str) -> str:
        (self.repo / name).write_text(value, encoding="utf-8")
        git(self.repo, "add", name)
        git(self.repo, "commit", "-qm", message)
        return git(self.repo, "rev-parse", "HEAD")

    def test_fast_forward_candidate_is_analysis_only(self):
        source = self.commit_file("source.txt", "source\n", "source")
        result = inspect_repository(str(self.repo), self.base, source, self.base)
        self.assertEqual(result["classification"], "fast_forward_candidate")
        self.assertEqual(result["decision"], "analysis_only")
        self.assertIsNone(result["candidate_tree"])
        self.assertFalse(result["inventory_complete"])
        self.assertTrue(result["read_only"])

    def test_source_already_in_target_is_no_op(self):
        target = self.commit_file("target.txt", "target\n", "target")
        result = inspect_repository(str(self.repo), self.base, self.base, target)
        self.assertEqual(result["classification"], "up_to_date")
        self.assertEqual(result["decision"], "no_op")

    def test_divergent_histories_report_merge_base_without_merging(self):
        source = self.commit_file("source.txt", "source\n", "source")
        git(self.repo, "reset", "--hard", self.base)
        target = self.commit_file("target.txt", "target\n", "target")
        before_refs = git(self.repo, "show-ref")
        before_status = git(self.repo, "status", "--porcelain")
        result = inspect_repository(str(self.repo), self.base, source, target)
        self.assertEqual(result["classification"], "divergent")
        self.assertEqual(result["merge_bases"], [self.base])
        self.assertEqual(result["decision"], "analysis_only")
        self.assertIsNone(result["candidate_tree"])
        self.assertEqual(git(self.repo, "show-ref"), before_refs)
        self.assertEqual(git(self.repo, "status", "--porcelain"), before_status)

    def test_unrelated_histories_fail_to_manual_review(self):
        source = self.commit_file("source.txt", "source\n", "source")
        git(self.repo, "checkout", "--orphan", "unrelated")
        git(self.repo, "rm", "-rf", ".")
        (self.repo / "other.txt").write_text("other\n", encoding="utf-8")
        git(self.repo, "add", "other.txt")
        git(self.repo, "commit", "-qm", "unrelated")
        target = git(self.repo, "rev-parse", "HEAD")
        result = inspect_repository(str(self.repo), self.base, source, target)
        self.assertEqual(result["classification"], "unrelated")
        self.assertEqual(result["decision"], "manual_review_required")
        self.assertEqual(result["merge_bases"], [])

    def test_unrelated_arbitrary_base_is_rejected(self):
        source = self.commit_file("source.txt", "source\\n", "source")
        git(self.repo, "checkout", "--orphan", "other-root")
        git(self.repo, "rm", "-rf", ".")
        (self.repo / "other.txt").write_text("other\\n", encoding="utf-8")
        git(self.repo, "add", "other.txt")
        git(self.repo, "commit", "-qm", "other root")
        arbitrary_base = git(self.repo, "rev-parse", "HEAD")
        git(self.repo, "checkout", "--orphan", "target-root")
        git(self.repo, "rm", "-rf", ".")
        (self.repo / "target.txt").write_text("target\\n", encoding="utf-8")
        git(self.repo, "add", "target.txt")
        git(self.repo, "commit", "-qm", "target root")
        target = git(self.repo, "rev-parse", "HEAD")
        with self.assertRaisesRegex(InspectionError, "base_commit must belong"):
            inspect_repository(str(self.repo), arbitrary_base, source, target)

    def test_non_merge_base_ancestor_is_rejected_for_related_histories(self):
        source = self.commit_file("source.txt", "source\\n", "source")
        git(self.repo, "reset", "--hard", self.base)
        target = self.commit_file("target.txt", "target\\n", "target")
        unrelated_to_both = self.commit_file("extra.txt", "extra\\n", "extra")
        # The extra commit is a descendant of target, so it cannot be the
        # shared base of source and target.
        with self.assertRaisesRegex(InspectionError, "base_commit must be a merge base"):
            inspect_repository(str(self.repo), unrelated_to_both, source, target)

    def test_object_format_mismatch_and_missing_object_fail_closed(self):
        with self.assertRaises(InspectionError):
            inspect_repository(str(self.repo), "0" * 64, self.base, self.base)
        with self.assertRaises(InspectionError):
            inspect_repository(str(self.repo), "0" * 40, self.base, self.base)

    def test_shallow_history_still_requires_existing_commit_pins(self):
        shallow_file = Path(git(self.repo, "rev-parse", "--git-path", "shallow"))
        if not shallow_file.is_absolute():
            shallow_file = self.repo / shallow_file
        shallow_file.write_text(self.base + "\\n", encoding="ascii")
        with self.assertRaisesRegex(InspectionError, "source_commit does not identify a commit object"):
            inspect_repository(str(self.repo), self.base, "f" * len(self.base), self.base)

    def test_shallow_history_is_not_reported_as_complete(self):
        shallow_file = Path(git(self.repo, "rev-parse", "--git-path", "shallow"))
        if not shallow_file.is_absolute():
            shallow_file = self.repo / shallow_file
        shallow_file.write_text(self.base + "\n", encoding="ascii")
        result = inspect_repository(str(self.repo), self.base, self.base, self.base)
        self.assertEqual(result["classification"], "shallow_or_incomplete")
        self.assertFalse(result["inventory_complete"])
        self.assertIsNone(result["candidate_tree"])


if __name__ == "__main__":
    unittest.main()
