#!/usr/bin/env python3
"""Offline regression checks for the #1011 vouch-onboarding writer gate."""
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]


class VouchOnboardingAuthorizationGateTests(unittest.TestCase):
    def test_script_gate_is_default_deny_and_precedes_helpers(self):
        script = (ROOT / "scripts/vouch-onboard.sh").read_text()
        gate = 'if [[ "${FSA_VOUCH_ONBOARDING_WRITES_ENABLED:-false}" != "true" ]]; then'
        self.assertIn(gate, script)
        self.assertIn("[vouch-onboard][writer-gate] blocked:", script)
        self.assertLess(script.index(gate), script.index('source "${SCRIPT_DIR}/vouch-registry.sh"'))
        self.assertLess(script.index(gate), script.index("post_issue_comment()"))
        self.assertLess(script.index(gate), script.index("auto_detect_dispatch_workflows()"))

    def test_workflow_gates_job_and_commit_step(self):
        workflow = (ROOT / ".github/workflows/vouch-onboard.yml").read_text()
        self.assertIn("vars.FSA_VOUCH_ONBOARDING_WRITES_ENABLED == 'true'", workflow)
        self.assertIn("FSA_VOUCH_ONBOARDING_WRITES_ENABLED: ${{ vars.FSA_VOUCH_ONBOARDING_WRITES_ENABLED }}", workflow)
        self.assertIn("if: vars.FSA_VOUCH_ONBOARDING_WRITES_ENABLED == 'true' && inputs.dry_run != 'true'", workflow)

    def test_gate_is_not_enabled_by_repository_changes(self):
        workflow = (ROOT / ".github/workflows/vouch-onboard.yml").read_text()
        script = (ROOT / "scripts/vouch-onboard.sh").read_text()
        self.assertNotIn("FSA_VOUCH_ONBOARDING_WRITES_ENABLED=true", workflow)
        self.assertNotIn("FSA_VOUCH_ONBOARDING_WRITES_ENABLED=true", script)


if __name__ == "__main__":
    unittest.main()
