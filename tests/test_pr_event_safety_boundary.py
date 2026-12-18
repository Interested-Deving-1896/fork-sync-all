import pathlib
import re
import unittest


ROOT = pathlib.Path(__file__).resolve().parents[1]
WORKFLOWS = ROOT / ".github" / "workflows"


def workflow_text(name):
    return (WORKFLOWS / name).read_text(encoding="utf-8")


class PrEventSafetyBoundaryTests(unittest.TestCase):
    def assert_read_only_permissions(self, text):
        permissions = re.search(
            r"(?ms)^permissions:\s*\n(?P<body>(?:[ \t]+[^\n]*\n)+)", text
        )
        self.assertIsNotNone(permissions, "explicit permissions block required")
        body = permissions.group("body")
        permission_entries = [
            line.strip() for line in body.splitlines() if line.strip()
        ]
        # Keep the workflow allowlist exact: no additional write-capable scope
        # (including id-token, actions, checks, packages, or deployments).
        self.assertEqual(permission_entries, ["contents: read"])

    def assert_no_pull_request_target_trigger(self, text):
        self.assertNotRegex(text, r"(?m)^\s*(?:-\s*)?pull_request_target(?::|\s*$)")

    def test_pr_automation_is_read_only_and_does_not_run_contributor_code(self):
        text = workflow_text("pr-automation.yml")
        self.assertIn("  pull_request:", text)
        self.assert_no_pull_request_target_trigger(text)
        self.assert_read_only_permissions(text)
        self.assertNotIn("secrets.", text)
        self.assertNotIn("actions/checkout", text)
        self.assertNotIn("scripts/pr-automation.sh", text)

    def test_vouch_handler_has_no_privileged_event_or_mutation(self):
        text = workflow_text("vouch-check-pr.yml")
        self.assertIn("  pull_request:", text)
        self.assert_no_pull_request_target_trigger(text)
        self.assert_read_only_permissions(text)
        self.assertNotIn("secrets.", text)
        self.assertNotIn("actions/checkout", text)
        self.assertNotIn("scripts/vouch-check-pr.sh", text)

    def test_labeler_has_no_write_token_or_pull_request_target(self):
        text = workflow_text("labeler.yml")
        self.assertIn("  pull_request:", text)
        self.assert_no_pull_request_target_trigger(text)
        self.assert_read_only_permissions(text)
        self.assertNotIn("secrets.", text)
        self.assertNotIn("actions/labeler", text)

    def test_pr_gate_is_read_only_and_does_not_post_comments(self):
        text = workflow_text("pr-gate.yml")
        self.assertIn("  pull_request:", text)
        self.assert_read_only_permissions(text)
        self.assertNotIn("issues: write", text)
        self.assertNotIn("pull-requests: write", text)
        self.assertNotIn("curl -sf -X POST", text)
        self.assertNotIn("secrets.", text)
        self.assertNotIn("actions/checkout", text)

    def test_accessibility_gate_is_read_only(self):
        text = workflow_text("a11y-pr-gate.yml")
        self.assertIn("  pull_request:", text)
        self.assert_read_only_permissions(text)
        self.assertNotIn("pull-requests: write", text)
        self.assertNotIn("checks: write", text)
        self.assertNotIn("actions/github-script", text)
        self.assertNotIn("secrets.", text)

    def test_comment_triggered_ai_is_disabled_without_model_secret(self):
        text = workflow_text("opencode.yml")
        self.assertIn("  workflow_dispatch:", text)
        self.assertNotIn("  issue_comment:", text)
        self.assertNotIn("  pull_request_review_comment:", text)
        self.assert_read_only_permissions(text)
        self.assertNotIn("ZHIPU_API_KEY", text)
        self.assertNotIn("anomalyco/opencode", text)
        self.assertNotIn("id-token: write", text)

    def test_auto_merge_has_no_automatic_trigger_or_writer(self):
        text = workflow_text("auto-merge-prs.yml")
        self.assertRegex(text, r"(?ms)^on:\s*\n  workflow_dispatch:\s*\n\s*\n")
        self.assertNotIn("workflow_run:", text)
        self.assertNotIn("schedule:", text)
        self.assert_read_only_permissions(text)
        self.assertNotIn("secrets.", text)
        self.assertNotIn("scripts/auto-merge-prs.sh", text)
        self.assertNotIn("actions/checkout", text)

    def test_merge_ready_has_no_writer_or_cross_repository_inputs(self):
        text = workflow_text("merge-ready-prs.yml")
        self.assertRegex(text, r"(?ms)^on:\s*\n  workflow_dispatch:\s*\n\s*\n")
        self.assert_read_only_permissions(text)
        self.assertNotIn("secrets.", text)
        self.assertNotIn("REPOS:", text)
        self.assertNotIn("scripts/merge-ready-prs.sh", text)
        self.assertNotIn("actions/checkout", text)

    def test_comment_triggered_vouch_management_is_deferred(self):
        text = workflow_text("vouch-manage.yml")
        self.assertIn("  workflow_dispatch:", text)
        self.assertNotIn("issue_comment:", text)
        self.assert_read_only_permissions(text)
        self.assertNotIn("secrets.", text)
        self.assertNotIn("SYNC_TOKEN", text)
        self.assertNotIn("curl", text)
        self.assertNotIn("gh pr create", text)
        self.assertNotIn("git push", text)
        self.assertNotIn("actions/checkout", text)


    def test_validate_config_pr_detection_uses_trusted_base_and_no_pat(self):
        text = workflow_text("validate-config.yml")
        self.assertIn("ref: ${{ github.event.pull_request.base.sha || github.sha }}", text)
        self.assertIn("persist-credentials: false", text)
        self.assertIn("GH_TOKEN: ${{ github.token }}", text)
        self.assertNotIn("secrets.SYNC_TOKEN", text)


if __name__ == "__main__":
    unittest.main()
