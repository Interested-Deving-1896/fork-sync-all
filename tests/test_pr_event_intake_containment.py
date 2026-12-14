"""Focused regression tests for the untrusted, read-only PR event intake."""
from pathlib import Path
import os
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = ROOT / ".github" / "workflows" / "pr-automation.yml"
SCRIPT = ROOT / "scripts" / "pr-automation.sh"


class PrEventIntakeContainmentTests(unittest.TestCase):
    def test_workflow_has_read_only_pr_event_intake_without_code_execution(self):
        text = WORKFLOW.read_text(encoding="utf-8")
        self.assertIn("pull_request:", text)
        self.assertNotIn("pull_request_target:", text)
        self.assertIn("types: [opened, synchronize, reopened, ready_for_review, converted_to_draft, closed]", text)
        self.assertIn("contents: read", text)
        self.assertIn("pull-requests: read", text)
        self.assertIn("issues: read", text)
        self.assertNotIn("contents: write", text)
        self.assertNotIn("pull-requests: write", text)
        self.assertNotIn("issues: write", text)
        self.assertNotIn("actions/checkout", text)
        self.assertNotIn("secrets.", text)
        self.assertNotIn("GH_TOKEN", text)
        self.assertNotIn("SYNC_TOKEN", text)
        self.assertNotIn("uses:", text)
        self.assertEqual(text.count("run: |"), 1)
        self.assertEqual(text.count("jobs:"), 1)
        self.assertEqual(text.count("    steps:"), 1)
        self.assertIn("EVENT_ACTION: ${{ github.event.action }}", text)
        self.assertIn("PR_HEAD_SHA: ${{ github.event.pull_request.head.sha }}", text)
        self.assertIn("PR_BASE_SHA: ${{ github.event.pull_request.base.sha }}", text)
        self.assertNotIn(r"\${{", text)
        self.assertIn('"$EVENT_ACTION"', text)
        self.assertIn('"$PR_HEAD_SHA"', text)
        self.assertIn('"$PR_BASE_SHA"', text)

    def test_legacy_entrypoint_is_inert_even_when_credentials_are_present(self):
        with tempfile.TemporaryDirectory() as temp:
            marker = Path(temp) / "curl-called"
            fake_curl = Path(temp) / "curl"
            fake_curl.write_text(
                "#!/usr/bin/env sh\nprintf called > \"$CURL_MARKER\"\nexit 99\n",
                encoding="utf-8",
            )
            fake_curl.chmod(0o755)
            env = os.environ.copy()
            env.update({
                "PATH": temp + os.pathsep + env.get("PATH", ""),
                "CURL_MARKER": str(marker),
                "GH_TOKEN": "fixture-not-a-real-token",
                "SYNC_TOKEN": "fixture-not-a-real-token",
                "REPO": "owner/repo",
                "PR_NUMBER": "1",
            })
            result = subprocess.run(
                ["bash", str(SCRIPT)],
                env=env,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("disabled", result.stdout)
            self.assertFalse(marker.exists(), "disabled entrypoint must not invoke curl")

    def test_script_has_valid_bash_syntax(self):
        result = subprocess.run(
            ["bash", "-n", str(SCRIPT)],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(result.returncode, 0, result.stderr)


if __name__ == "__main__":
    unittest.main()
