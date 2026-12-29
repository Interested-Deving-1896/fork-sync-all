"""Static regression tests for the Vouch Manage workflow trust boundary."""

from pathlib import Path
import re
import unittest


WORKFLOW = Path(__file__).resolve().parents[1] / ".github" / "workflows" / "vouch-manage.yml"


class VouchManageWorkflowSafetyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.text = WORKFLOW.read_text(encoding="utf-8")

    def test_manual_dispatch_is_reachable(self):
        self.assertIn("github.event_name == 'workflow_dispatch' ||", self.text)
        self.assertIn("COMMAND_INPUT: ${{ github.event.inputs.command || '' }}", self.text)
        self.assertIn("USERNAME_INPUT: ${{ github.event.inputs.username || '' }}", self.text)
        self.assertIn("TRIGGER_EVENT: ${{ github.event_name }}", self.text)

    def test_dispatcher_is_checked_as_requester(self):
        self.assertIn("COMMENTER: ${{ github.event.comment.user.login || github.actor }}", self.text)
        self.assertIn("admin|maintain|write)", self.text)

    def test_automatic_github_token_is_read_only(self):
        permissions = re.search(r"(?ms)^permissions:\\n(.*?)(?=^jobs:)", self.text)
        self.assertIsNotNone(permissions)
        self.assertIn("contents: read", permissions.group(1))
        self.assertNotRegex(permissions.group(1), r"(?m)^\\s*(?:issues|pull-requests|contents):\\s*write")

    def test_user_controlled_fields_are_bounded_and_single_line(self):
        self.assertIn(r're.fullmatch(r"[A-Za-z0-9_-]{1,39}", username)', self.text)
        self.assertIn("len(reason) > 500", self.text)
        self.assertIn("ord(char) < 32 or ord(char) == 127", self.text)

    def test_dry_run_skips_registry_write(self):
        self.assertIn("DRY_RUN_INPUT: ${{ github.event.inputs.dry_run || 'false' }}", self.text)
        self.assertIn("steps.cmd.outputs.dry_run != 'true'", self.text)

    def test_comment_reaction_is_not_run_for_manual_dispatch(self):
        self.assertIn("if: always() && github.event_name == 'issue_comment'", self.text)

    def test_checkout_action_remains_pinned(self):
        self.assertIn("actions/checkout@9c091bb21b7c1c1d1991bb908d89e4e9dddfe3e0", self.text)


if __name__ == "__main__":
    unittest.main()
