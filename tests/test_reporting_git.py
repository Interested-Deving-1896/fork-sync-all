import subprocess
import tempfile
import unittest
from pathlib import Path

from scripts.reporting_git import GitEvidenceError, collect


def run(repo: Path, *args: str) -> str:
    return subprocess.run(
        ["git", "-C", str(repo), *args], check=True, text=True,
        stdout=subprocess.PIPE, stderr=subprocess.PIPE,
    ).stdout.strip()


class GitReportingAdapterTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.repo = Path(self.temp.name)
        run(self.repo, "init", "-q")
        run(self.repo, "branch", "-M", "main")
        run(self.repo, "config", "user.name", "FSA Test")
        run(self.repo, "config", "user.email", "fsa-test@example.invalid")
        (self.repo / "tracked.txt").write_text("first\n", encoding="utf-8")
        run(self.repo, "add", "tracked.txt")
        run(self.repo, "commit", "-qm", "initial")
        self.commit = run(self.repo, "rev-parse", "HEAD")

    def tearDown(self):
        self.temp.cleanup()

    def test_reachable_commit_is_verified_and_read_only(self):
        result = collect(self.repo, self.commit, "HEAD")
        self.assertEqual("verified", result["commit"]["verification_state"])
        self.assertTrue(result["commit"]["reachable_from_ref"])
        self.assertEqual(self.commit, result["commit"]["sha"])
        self.assertFalse(result["adapter"]["network_accessed"])
        self.assertFalse(result["adapter"]["mutations_performed"])
        self.assertEqual("verified", result["evidence"][0]["state"])
        self.assertEqual(["A\ttracked.txt"], result["commit"]["changed_paths"])

    def test_existing_but_unreachable_commit_is_inconclusive(self):
        run(self.repo, "checkout", "--orphan", "unrelated")
        (self.repo / "tracked.txt").unlink(missing_ok=True)
        (self.repo / "other.txt").write_text("other\n", encoding="utf-8")
        run(self.repo, "add", "other.txt")
        run(self.repo, "commit", "-qm", "unrelated root")
        result = collect(self.repo, self.commit, "HEAD")
        self.assertEqual("inconclusive", result["commit"]["verification_state"])
        self.assertFalse(result["commit"]["reachable_from_ref"])

    def test_merge_commit_uses_first_parent_change_view(self):
        run(self.repo, "checkout", "-qb", "feature")
        (self.repo / "feature.txt").write_text("feature\\n", encoding="utf-8")
        run(self.repo, "add", "feature.txt")
        run(self.repo, "commit", "-qm", "feature change")
        run(self.repo, "checkout", "main")
        (self.repo / "main.txt").write_text("main\\n", encoding="utf-8")
        run(self.repo, "add", "main.txt")
        run(self.repo, "commit", "-qm", "main change")
        run(self.repo, "merge", "--no-ff", "feature", "-m", "merge feature")
        merge_sha = run(self.repo, "rev-parse", "HEAD")
        result = collect(self.repo, merge_sha, "HEAD")
        self.assertEqual(2, len(result["commit"]["parents"]))
        self.assertTrue(result["commit"]["changed_paths"])
        self.assertTrue(any("feature.txt" in path for path in result["commit"]["changed_paths"]))
        self.assertNotIn("email", result["commit"]["author"])
        self.assertNotIn("email", result["commit"]["committer"])

    def test_rejects_abbreviated_commit_ids(self):
        with self.assertRaises(GitEvidenceError):
            collect(self.repo, self.commit[:8], "HEAD")

    def test_rejects_missing_ref(self):
        with self.assertRaises(GitEvidenceError):
            collect(self.repo, self.commit, "refs/heads/does-not-exist")


if __name__ == "__main__":
    unittest.main()
