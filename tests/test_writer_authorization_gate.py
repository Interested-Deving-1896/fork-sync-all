#!/usr/bin/env python3
"""Offline regression tests for the #1011 writer fail-closed boundary."""
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = (
    "scripts/sync-fsa-forks.sh",
    "scripts/upstream-prs.sh",
    "scripts/upstream-commits.sh",
    "scripts/rebase-prs.sh",
    "scripts/pre-flush-prep.sh",
    "scripts/critical-deploy-github.sh",
    "scripts/critical-deploy-gitlab.sh",
    "scripts/critical-deploy.sh",
    "scripts/import-repo.sh",
    "scripts/mirror-orgs.sh",
    "scripts/mirror-osp-to-gitlab.sh",
    "scripts/org-storage-maintenance.sh",
    "scripts/provision-maintenance.sh",
    "scripts/rebase-lts.sh",
    "scripts/resolve-failures.sh",
    "scripts/setup-osp-mirrors.sh",
    "scripts/reconcile-org-refs.sh",
    "scripts/sync-all-forks.sh",
    "scripts/add-mirror-repo.sh",
    "scripts/mirror-to-osp.sh",
    "scripts/sync-forks.sh",
    "scripts/sync-from-gitlab.sh",
    "scripts/sync-pieroproietti-forks.sh",
    "scripts/sync-pieroproietti-gl-forks.sh",
    "scripts/init-kde-groups-mirror.py",
    "scripts/sync-kde-groups-mirrors.sh",
    "scripts/sync-kde-neon-mirrors.sh",
    "scripts/sync-eggs-docs-to-book.sh",
    "scripts/cleanup-branches.sh",
    "scripts/mirror-artifacts.sh",
    "scripts/sync-upstream-mirrors.sh",
    "scripts/rerun-after-rate-limit.sh",
    "scripts/pin-version.sh",
    "scripts/pin-profile.sh",
    "scripts/pin-issues.sh",
    "scripts/resolve-ci.sh",
    "scripts/create-readmes.sh",
    "scripts/push-with-rebase-retry.sh",
)

WORKFLOWS = (
    ".github/workflows/pre-flush-prep.yml",
    ".github/workflows/rebase-prs.yml",
    ".github/workflows/sync-fsa-forks.yml",
    ".github/workflows/upstream-commits.yml",
    ".github/workflows/upstream-prs.yml",
    ".github/workflows/add-mirror-repo.yml",
    ".github/workflows/critical-deploy-all.yml",
    ".github/workflows/critical-deploy-github-ooc.yml",
    ".github/workflows/critical-deploy-github-osp.yml",
    ".github/workflows/critical-deploy-gitlab.yml",
    ".github/workflows/critical-deploy.yml",
    ".github/workflows/fork-neon-repos.yml",
    ".github/workflows/mirror-to-osp.yml",
    ".github/workflows/org-storage-maintenance.yml",
    ".github/workflows/provision-maintenance.yml",
    ".github/workflows/cleanup-branches.yml",
    ".github/workflows/mirror-artifacts.yml",
    ".github/workflows/rate-limit-rerun.yml",
    ".github/workflows/setup-osp-mirrors.yml",
    ".github/workflows/sync-pieroproietti-forks.yml",
    ".github/workflows/pin-manager.yml",
    ".github/workflows/resolve-ci.yml",
    ".github/workflows/create-readmes.yml",
    ".github/workflows/token-health.yml",
    ".github/workflows/notify-poller.yml",
    ".github/workflows/workflow-completion-router.yml",
    ".github/workflows/update-book-index.yml",
    ".github/workflows/update-workflow-triggers-doc.yml",
    ".github/workflows/eco-audit.yml",
    ".github/workflows/sync-uaa-vendor.yml",
)

class WriterGateTests(unittest.TestCase):
    def test_writer_workflows_are_disabled_without_explicit_variable(self):
        for relative in WORKFLOWS:
            with self.subTest(workflow=relative):
                content = (ROOT / relative).read_text()
                self.assertIn("FSA_WRITER_AUTOMATION_ENABLED", content)


    def test_documentation_and_vendor_writer_jobs_are_job_gated(self):
        for relative in (
            ".github/workflows/update-book-index.yml",
            ".github/workflows/update-workflow-triggers-doc.yml",
            ".github/workflows/eco-audit.yml",
            ".github/workflows/sync-uaa-vendor.yml",
        ):
            with self.subTest(workflow=relative):
                content = (ROOT / relative).read_text()
                self.assertIn("vars.FSA_WRITER_AUTOMATION_ENABLED == 'true'", content)
                self.assertIn("permissions:\\n  contents: read", content)
                self.assertIn("contents: write", content)
                self.assertIn("FSA_WRITER_AUTOMATION_ENABLED: ${{ vars.FSA_WRITER_AUTOMATION_ENABLED }}", content)

    def test_each_writer_has_default_deny_gate(self):
        for relative in SCRIPTS:
            with self.subTest(script=relative):
                content = (ROOT / relative).read_text()
                shell_gate = 'FSA_WRITER_AUTOMATION_ENABLED:-false'
                python_gate = 'os.environ.get("FSA_WRITER_AUTOMATION_ENABLED") != "true"'
                self.assertTrue(shell_gate in content or python_gate in content)
                self.assertIn('!= "true"', content)
                self.assertIn('[writer-gate] blocked', content)

    def test_gate_precedes_credential_validation(self):
        for relative in SCRIPTS:
            with self.subTest(script=relative):
                content = (ROOT / relative).read_text()
                gate_pos = content.index('[writer-gate] blocked')
                credential_positions = [
                    pos for token in ('GH_TOKEN is required', 'SYNC_TOKEN is required',
                                      'GITLAB_TOKEN is required')
                    if (pos := content.find(token)) >= 0
                ]
                if credential_positions:
                    self.assertLess(gate_pos, min(credential_positions))

    def test_missing_or_false_flag_is_not_write_authorization(self):
        gate = 'FSA_WRITER_AUTOMATION_ENABLED:-false'
        self.assertIn(gate, (ROOT / SCRIPTS[0]).read_text())

if __name__ == "__main__":
    unittest.main()
