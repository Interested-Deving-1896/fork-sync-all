import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "pr-mr-adapters.py"
GH = ROOT / "tests" / "fixtures" / "pr-mr-github-pr.json"
GL = ROOT / "tests" / "fixtures" / "pr-mr-gitlab-mr.json"


class ProviderAdapterTests(unittest.TestCase):
    def run_adapter(self, provider, payload):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "provider.json"
            path.write_text(json.dumps(payload), encoding="utf-8")
            return subprocess.run(
                [sys.executable, str(SCRIPT), "--provider", provider, "--input", str(path)],
                capture_output=True, text=True, check=False,
            )

    def test_github_pr_normalizes_repository_branches_and_draft(self):
        raw = json.loads(GH.read_text(encoding="utf-8"))
        result = self.run_adapter("github", raw)
        self.assertEqual(result.returncode, 0, result.stderr)
        item = json.loads(result.stdout)
        self.assertEqual(item["platform"], "github")
        self.assertEqual((item["namespace"], item["repository"]), ("Interested-Deving-1896", "fork-sync-all"))
        self.assertEqual(item["source_branch"], "feat/pr-mr-interoperability-contract")
        self.assertEqual(item["target_branch"], "main")
        self.assertTrue(item["draft"])
        self.assertEqual(item["state"], "open")

    def test_gitlab_mr_normalizes_nested_project_path_and_sha(self):
        raw = json.loads(GL.read_text(encoding="utf-8"))
        result = self.run_adapter("gitlab", raw)
        self.assertEqual(result.returncode, 0, result.stderr)
        item = json.loads(result.stdout)
        self.assertEqual(item["platform"], "gitlab")
        self.assertEqual((item["namespace"], item["repository"]), ("openos-project/ops", "fork-sync-all"))
        self.assertEqual(item["project_id"], 83526937)
        self.assertEqual(item["head_sha"], raw["diff_refs"]["head_sha"])
        self.assertEqual(item["state"], "open")

    def test_github_merged_is_not_reported_as_closed(self):
        raw = json.loads(GH.read_text(encoding="utf-8"))
        raw["state"] = "closed"
        raw["merged"] = True
        raw["merged_at"] = "2026-11-28T20:00:00Z"
        item = json.loads(self.run_adapter("github", raw).stdout)
        self.assertEqual(item["state"], "merged")

    def test_gitlab_unknown_state_fails_closed(self):
        raw = json.loads(GL.read_text(encoding="utf-8"))
        raw["state"] = "locked"
        result = self.run_adapter("gitlab", raw)
        self.assertEqual(result.returncode, 2)
        self.assertIn("unknown provider lifecycle", result.stderr)

    def test_github_missing_base_repository_fails_closed(self):
        raw = json.loads(GH.read_text(encoding="utf-8"))
        del raw["base"]["repo"]["full_name"]
        result = self.run_adapter("github", raw)
        self.assertEqual(result.returncode, 2)
        self.assertIn("base.repo.full_name", result.stderr)

    def test_gitlab_project_identity_is_not_guessed_from_short_path(self):
        raw = json.loads(GL.read_text(encoding="utf-8"))
        raw["project_path"] = "fork-sync-all"
        result = self.run_adapter("gitlab", raw)
        self.assertEqual(result.returncode, 2)
        self.assertIn("namespace and project", result.stderr)


if __name__ == "__main__":
    unittest.main()
