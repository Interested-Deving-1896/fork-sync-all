"""Focused regression tests for untrusted PR and pull_request_target intake."""
from pathlib import Path
import os
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
WORKFLOWS = (
    ROOT / ".github" / "workflows" / "pr-automation.yml",
    ROOT / ".github" / "workflows" / "vouch-check-pr.yml",
    ROOT / ".github" / "workflows" / "labeler.yml",
)
SCRIPTS = (
    ROOT / "scripts" / "pr-automation.sh",
    ROOT / "scripts" / "vouch-check-pr.sh",
)


class PrEventIntakeContainmentTests(unittest.TestCase):
    def test_ordinary_pr_intake_has_no_privileged_execution(self):
        text = WORKFLOWS[0].read_text(encoding="utf-8")
        self.assertIn("pull_request:", text)
        self.assertNotIn("pull_request_target:", text)
        self.assertIn("contents: read", text)
        self.assertIn("pull-requests: read", text)
        self.assertIn("issues: read", text)
        self.assertNotIn("contents: write", text)
        self.assertNotIn("pull-requests: write", text)
        self.assertNotIn("issues: write", text)
        self.assertNotIn("uses: actions/checkout", text)
        self.assertNotIn("secrets.", text)
        self.assertNotIn("GH_TOKEN", text)
        self.assertNotIn("SYNC_TOKEN", text)
        self.assertNotIn("uses:", text)

    def test_pull_request_target_workflows_are_quarantined(self):
        for path in WORKFLOWS[1:]:
            with self.subTest(path=path.name):
                text = path.read_text(encoding="utf-8")
                self.assertIn("pull_request_target", text)
                self.assertIn("if: false", text)
                self.assertIn("contents: none", text)
                self.assertIn("pull-requests: none", text)
                self.assertIn("issues: none", text)
                self.assertNotIn("uses:", text)
                self.assertNotIn("secrets.", text)
                self.assertNotIn("GH_TOKEN", text)
                self.assertNotIn("SYNC_TOKEN", text)
                self.assertNotIn("uses: actions/checkout", text)


    def test_auto_merge_workflow_is_quarantined(self):
        path = ROOT / ".github" / "workflows" / "auto-merge-prs.yml"
        text = path.read_text(encoding="utf-8")
        self.assertIn("workflow_run:", text)
        self.assertIn("schedule:", text)
        self.assertIn("workflow_dispatch:", text)
        self.assertIn("if: false", text)
        self.assertIn("contents: none", text)
        self.assertIn("pull-requests: none", text)
        self.assertIn("issues: none", text)
        self.assertNotIn("contents: write", text)
        self.assertNotIn("pull-requests: write", text)
        self.assertNotIn("secrets.", text)
        self.assertNotIn("SYNC_TOKEN", text)
        self.assertNotIn("GH_TOKEN", text)
        self.assertNotIn("actions/checkout", text)
        self.assertNotIn("scripts/auto-merge-prs.sh", text)
        self.assertNotIn("DELETE_BRANCH", text)


    def test_pr_gate_uses_minimal_comment_permissions(self):
        path = ROOT / ".github" / "workflows" / "pr-gate.yml"
        text = path.read_text(encoding="utf-8")
        self.assertIn("pull_request:", text)
        self.assertIn("contents: read", text)
        self.assertIn("pull-requests: read", text)
        self.assertIn("issues: write", text)
        self.assertNotIn("pull-requests: write", text)
        self.assertNotIn("contents: write", text)
        self.assertNotIn("secrets.", text)
        self.assertIn("GH_TOKEN: ${{ github.token }}", text)
        self.assertNotIn("uses: actions/checkout", text)


    def test_legacy_writer_entrypoints_are_inert_with_fake_credentials(self):
        with tempfile.TemporaryDirectory() as temp:
            marker = Path(temp) / "curl-called"
            fake_curl = Path(temp) / "curl"
            fake_curl.write_text(
                "#!/usr/bin/env sh\\nprintf called > \"$CURL_MARKER\"\\nexit 99\\n",
                encoding="utf-8",
            )
            fake_curl.chmod(0o755)
            for script in SCRIPTS:
                with self.subTest(script=script.name):
                    env = os.environ.copy()
                    env.update({
                        "PATH": temp + os.pathsep + env.get("PATH", ""),
                        "CURL_MARKER": str(marker),
                        "GH_TOKEN": "fixture-not-a-real-token",
                        "SYNC_TOKEN": "fixture-not-a-real-token",
                        "REPO": "owner/repo",
                        "PR_NUMBER": "1",
                        "PR_AUTHOR": "untrusted-fixture",
                    })
                    result = subprocess.run(
                        ["bash", str(script)],
                        env=env,
                        capture_output=True,
                        text=True,
                        check=False,
                    )
                    self.assertEqual(result.returncode, 0, result.stderr)
                    self.assertIn("disabled", (result.stdout + result.stderr).lower())
                    self.assertFalse(marker.exists(), "disabled entrypoint must not invoke curl")

    def test_legacy_entrypoints_have_valid_bash_syntax(self):
        for script in SCRIPTS:
            with self.subTest(script=script.name):
                result = subprocess.run(
                    ["bash", "-n", str(script)],
                    capture_output=True,
                    text=True,
                    check=False,
                )
                self.assertEqual(result.returncode, 0, result.stderr)


if __name__ == "__main__":
    unittest.main()
