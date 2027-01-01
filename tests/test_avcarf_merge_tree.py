from __future__ import annotations

import subprocess
import tempfile
import unittest
from pathlib import Path

from scripts.avcarf_merge_tree import ReconciliationError, _snapshot, reconcile_candidate_tree


def git(path: Path, *args: str) -> str:
    result = subprocess.run(
        ["git", "-C", str(path), *args], check=True, capture_output=True, text=True
    )
    return result.stdout.strip()


class IsolatedMergeTreeTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.repo = self.root / "repo"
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

    def branch_commit(self, name: str, filename: str, value: str) -> str:
        git(self.repo, "checkout", "-q", "-b", name, self.base)
        (self.repo / filename).write_text(value, encoding="utf-8")
        git(self.repo, "add", filename)
        git(self.repo, "commit", "-qm", name)
        return git(self.repo, "rev-parse", "HEAD")

    def test_snapshot_detects_local_config_and_detached_head_changes(self):
        initial = _snapshot(self.repo, 10)
        git(self.repo, "config", "avcarf.test-setting", "changed")
        changed_config = _snapshot(self.repo, 10)
        self.assertNotEqual(initial[3], changed_config[3], "local config drift was not detected")
        git(self.repo, "checkout", "--detach", "-q", self.base)
        detached_head = _snapshot(self.repo, 10)
        self.assertNotEqual(changed_config[1], detached_head[1], "HEAD state drift was not detected")

    def test_clean_merge_emits_tree_from_isolated_database_only(self):
        source = self.branch_commit("source", "source.txt", "source\n")
        target = self.branch_commit("target", "target.txt", "target\n")
        before = (git(self.repo, "show-ref"), git(self.repo, "status", "--porcelain"))
        result = reconcile_candidate_tree(str(self.repo), self.base, source, target)
        self.assertEqual(result["verdict"], "candidate_tree_computed_unqualified")
        self.assertTrue(result["candidate_tree"])
        self.assertTrue(result["isolated_object_database"])
        self.assertEqual(before, (git(self.repo, "show-ref"), git(self.repo, "status", "--porcelain")))

    def test_conflict_never_emits_candidate(self):
        source = self.branch_commit("source", "same.txt", "source\n")
        target = self.branch_commit("target", "same.txt", "target\n")
        result = reconcile_candidate_tree(str(self.repo), self.base, source, target)
        self.assertEqual(result["verdict"], "conflicts_present")
        self.assertIsNone(result["candidate_tree"])
        self.assertIn("same.txt", result["conflict_diagnostics"])

    def test_repository_external_merge_driver_is_not_executed(self):
        (self.repo / ".gitattributes").write_text("*.txt merge=avcarf_probe\n", encoding="utf-8")
        (self.repo / "same.txt").write_text("base\n", encoding="utf-8")
        git(self.repo, "add", ".gitattributes", "same.txt")
        git(self.repo, "commit", "-qm", "add merge-driver attribute")
        self.base = git(self.repo, "rev-parse", "HEAD")
        marker = self.root / "external-driver-ran"
        source = self.branch_commit("driver-source", "same.txt", "source\n")
        target = self.branch_commit("driver-target", "same.txt", "target\n")
        git(self.repo, "config", "merge.avcarf_probe.name", "untrusted test driver")
        git(self.repo, "config", "merge.avcarf_probe.driver", f"touch {marker}")
        result = reconcile_candidate_tree(str(self.repo), self.base, source, target)
        self.assertFalse(marker.exists(), "repository-configured external merge driver was executed")
        self.assertEqual(result["verdict"], "conflicts_present")
        self.assertIsNone(result["candidate_tree"])

    def test_repository_fsmonitor_hook_is_not_executed(self):
        marker = self.root / "fsmonitor-hook-ran"
        hook = self.root / "fsmonitor-hook"
        hook.write_text(
            "#!/bin/sh\ntouch " + str(marker) + "\nprintf 'token\\n'\n",
            encoding="utf-8",
        )
        hook.chmod(0o755)
        source = self.branch_commit("fsmonitor-source", "source.txt", "source\\n")
        target = self.branch_commit("fsmonitor-target", "target.txt", "target\\n")
        git(self.repo, "config", "core.fsmonitor", str(hook))
        result = reconcile_candidate_tree(str(self.repo), self.base, source, target)
        self.assertFalse(marker.exists(), "repository-configured fsmonitor hook was executed")
        self.assertEqual(result["verdict"], "candidate_tree_computed_unqualified")

    def test_non_unique_or_incorrect_base_fails_closed(self):
        source = self.branch_commit("source", "source.txt", "source\n")
        target = self.branch_commit("target", "target.txt", "target\n")
        with self.assertRaisesRegex(ReconciliationError, "ancestor of both pinned tips"):
            reconcile_candidate_tree(str(self.repo), source, source, target)

    def test_bare_repository_is_rejected(self):
        bare = self.root / "bare.git"
        git(self.repo, "clone", "-q", "--bare", str(self.repo), str(bare))
        with self.assertRaisesRegex(ReconciliationError, "non-bare"):
            reconcile_candidate_tree(str(bare), self.base, self.base, self.base)


if __name__ == "__main__":
    unittest.main()
