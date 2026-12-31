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

    def test_unrelated_histories_rejected_by_pinned_base_contract(self):
        source = self.commit_file("source.txt", "source\\n", "source")
        git(self.repo, "checkout", "--orphan", "unrelated")
        git(self.repo, "rm", "-rf", ".")
        (self.repo / "other.txt").write_text("other\\n", encoding="utf-8")
        git(self.repo, "add", "other.txt")
        git(self.repo, "commit", "-qm", "unrelated")
        target = git(self.repo, "rev-parse", "HEAD")
        # An unrelated target cannot share the exact pinned base. The
        # request is invalid under the common-ancestor input contract and
        # must fail closed rather than claim an unrelated-history verdict.
        with self.assertRaisesRegex(InspectionError, "base_commit must be an ancestor"):
            inspect_repository(str(self.repo), self.base, source, target)

    def test_object_format_mismatch_and_missing_object_fail_closed(self):
        with self.assertRaises(InspectionError):
            inspect_repository(str(self.repo), "0" * 64, self.base, self.base)
        with self.assertRaises(InspectionError):
            inspect_repository(str(self.repo), "0" * 40, self.base, self.base)

    def test_shallow_history_still_requires_existing_commit_pins(self):
        shallow_file = Path(git(self.repo, "rev-parse", "--git-path", "shallow"))
        if not shallow_file.is_absolute():
            shallow_file = self.repo / shallow_file
        shallow_file.write_text(self.base + "\n", encoding="ascii")
        with self.assertRaisesRegex(InspectionError, "source_commit does not resolve to a commit object"):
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
