"""Regression tests for the fail-closed template-pollution cleanup boundary."""

import os
from pathlib import Path
import subprocess
import unittest


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "cleanup-pollution.sh"
WORKFLOW = ROOT / ".github" / "workflows" / "cleanup-pollution.yml"


class CleanupPollutionFailClosedTests(unittest.TestCase):
    def test_live_mode_is_rejected_before_credentials_or_provider_calls(self):
        env = os.environ.copy()
        env.pop("SYNC_TOKEN", None)
        env.pop("GITLAB_TOKEN", None)
        env["DRY_RUN"] = "false"
        result = subprocess.run(
            ["bash", str(SCRIPT)],
            cwd=ROOT,
            env=env,
            text=True,
            capture_output=True,
            check=False,
        )
        self.assertEqual(result.returncode, 2)
        self.assertIn("live template-pollution cleanup is disabled", result.stderr)
        self.assertNotIn("SYNC_TOKEN is required", result.stderr)

    def test_non_true_values_are_rejected(self):
        env = os.environ.copy()
        env.pop("SYNC_TOKEN", None)
        env["DRY_RUN"] = "0"
        result = subprocess.run(
            ["bash", str(SCRIPT)],
            cwd=ROOT,
            env=env,
            text=True,
            capture_output=True,
            check=False,
        )
        self.assertEqual(result.returncode, 2)
        self.assertIn("live template-pollution cleanup is disabled", result.stderr)

    def test_default_mode_remains_dry_run(self):
        content = SCRIPT.read_text(encoding="utf-8")
        self.assertIn('DRY_RUN="${DRY_RUN:-true}"', content)

    def test_workflow_cannot_select_live_mode(self):
        content = WORKFLOW.read_text(encoding="utf-8")
        self.assertIn('DRY_RUN: "true"', content)
        self.assertNotIn("inputs.dry_run", content)
        self.assertNotIn("dry_run:", content)


if __name__ == "__main__":
    unittest.main()
