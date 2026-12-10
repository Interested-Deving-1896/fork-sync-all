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


if __name__ == "__main__":
    unittest.main()
