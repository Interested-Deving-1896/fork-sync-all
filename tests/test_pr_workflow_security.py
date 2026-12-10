import os
import re
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WORKFLOWS = os.path.join(ROOT, ".github", "workflows")


def read_workflow(name):
    with open(os.path.join(WORKFLOWS, name), encoding="utf-8") as stream:
        return stream.read()


class PullRequestWorkflowSecurityTests(unittest.TestCase):
    def test_ordinary_pr_automation_is_read_only_and_does_not_checkout(self):
        text = read_workflow("pr-automation.yml")
        self.assertIn("pull_request:", text)
        self.assertNotIn("pull_request_target:", text)
        self.assertNotRegex(text, r"(?m)^\s*- uses: actions/checkout")
        self.assertNotRegex(text, r"(?m)^\s*run:.*scripts/")
        self.assertNotIn("secrets.", text)
        self.assertNotIn("SYNC_TOKEN", text)
        self.assertNotRegex(text, r"(?m)^\s*(contents|pull-requests|issues):\s*write")

    def test_pr_gate_has_no_write_permissions_or_comment_mutations(self):
        text = read_workflow("pr-gate.yml")
        self.assertNotRegex(text, r"(?m)^\s*(contents|pull-requests|issues):\s*write")
        self.assertNotIn("/issues/", text)
        self.assertNotIn("-X POST", text)
        self.assertNotIn("secrets.", text)

    def test_vouch_target_writer_is_contained(self):
        text = read_workflow("vouch-check-pr.yml")
        self.assertNotIn("pull_request_target:", text)
        self.assertNotRegex(text, r"(?m)^\s*- uses: actions/checkout")
        self.assertNotIn("SYNC_TOKEN", text)
        self.assertNotIn("scripts/vouch-check-pr.sh", text)
        self.assertNotRegex(text, r"(?m)^\s*(contents|pull-requests|issues):\s*write")

    def test_labeler_target_workflow_is_pinned_metadata_only(self):
        text = read_workflow("labeler.yml")
        self.assertIn("pull_request_target:", text)
        self.assertRegex(text, r"uses: actions/labeler@[0-9a-f]{40}")
        self.assertNotRegex(text, r"(?m)^\s*- uses: actions/checkout")
        self.assertNotRegex(text, r"(?m)^\s*run:")
        self.assertNotIn("SYNC_TOKEN", text)

    def test_legacy_pr_automation_script_is_disabled(self):
        path = os.path.join(ROOT, "scripts", "pr-automation.sh")
        with open(path, encoding="utf-8") as stream:
            text = stream.read()
        self.assertIn("disabled", text)
        self.assertNotIn("curl ", text)
        self.assertNotIn("enablePullRequestAutoMerge", text)


    def test_accessibility_gate_is_read_only(self):
        text = read_workflow("a11y-pr-gate.yml")
        self.assertNotRegex(text, r"(?m)^\\s*(contents|pull-requests|checks):\\s*write")
        self.assertNotIn("actions/github-script", text)

    def test_secret_bearing_workflows_do_not_run_on_pull_request(self):
        for name in ("readme-subsystem.yml", "xnulinux-evidence-gate.yml",
                     "sync-to-bugzilla.yml", "codeql-analysis.yml"):
            text = read_workflow(name)
            self.assertNotIn("pull_request:", text, name)

    def test_readme_pr_validation_is_credential_free(self):
        text = read_workflow("readme-subsystem-pr-validation.yml")
        self.assertIn("pull_request:", text)
        self.assertNotIn("secrets.", text)
        self.assertNotIn("persist-credentials: true", text)
        self.assertNotRegex(text, r"(?m)^\\s*(contents|pull-requests|issues):\\s*write")

    def test_xnulinux_pr_tests_are_credential_free(self):
        text = read_workflow("xnulinux-evidence-gate-pr-tests.yml")
        self.assertIn("pull_request:", text)
        self.assertNotIn("secrets.", text)
        self.assertNotRegex(text, r"(?m)^\\s*(contents|pull-requests|issues):\\s*write")

    def test_checks_workflow_has_no_secret_reference_or_write_permissions(self):
        text = read_workflow("checks.yml")
        self.assertNotIn("secrets.", text)
        self.assertNotRegex(text, r"(?m)^\\s*(contents|pull-requests|issues|checks):\\s*write")


    def test_pr_validation_workflows_use_read_only_permissions(self):
        paths = (
            "ci.yaml", "checks.yml", "fsa-api-containment.yml",
            "enforce-agnostic-vendor.yml", "build-arm64.yml",
            "readme-updater-validation.yml", "build-x86.yml", "build.yml",
            "hw-detect-ci.yml",
        )
        for name in paths:
            text = read_workflow(name)
            self.assertRegex(text, r"(?m)^permissions:\\s*\\n(?:[ \\t]+[a-z-]+: read\\s*\\n)+",
                             name)
            self.assertNotRegex(text, r"(?m)^\\s*(contents|pull-requests|issues|checks):\\s*write", name)


if __name__ == "__main__":
    unittest.main()
