import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WORKFLOWS = ROOT / ".github" / "workflows"


class CurrentMainContainmentTests(unittest.TestCase):
    def read(self, name):
        return (WORKFLOWS / name).read_text(encoding="utf-8")

    def test_vouch_is_unprivileged_pull_request_intake(self):
        text = self.read("vouch-check-pr.yml")
        self.assertIn("  pull_request:", text)
        self.assertNotIn("pull_request_target", text)
        self.assertIn("  pull-requests: read", text)
        self.assertNotIn("pull-requests: write", text)
        self.assertNotIn("issues: write", text)
        self.assertNotIn("actions/checkout", text)
        self.assertNotIn("SYNC_TOKEN", text)
        self.assertNotIn("secrets.", text)
        self.assertNotIn("scripts/vouch-check-pr.sh", text)

    def test_labeler_writer_is_disabled_and_read_only(self):
        text = self.read("labeler.yml")
        self.assertIn("  pull-requests: read", text)
        self.assertNotIn("pull-requests: write", text)
        self.assertNotIn("issues: write", text)
        self.assertNotIn("actions/labeler", text)
        self.assertIn("if: ${{ false }}", text)

    def test_automatic_merge_writer_is_disabled_and_read_only(self):
        text = self.read("auto-merge-prs.yml")
        self.assertIn("if: ${{ false }}", text)
        self.assertIn("  contents: read", text)
        self.assertIn("  pull-requests: read", text)
        self.assertNotIn("contents: write", text)
        self.assertNotIn("pull-requests: write", text)
        self.assertNotIn("SYNC_TOKEN", text)
        self.assertNotIn("scripts/auto-merge-prs.sh", text)
        self.assertNotIn("gh pr merge", text)

    def test_merge_ready_writer_is_disabled_and_read_only(self):
        text = self.read("merge-ready-prs.yml")
        self.assertIn("if: ${{ false }}", text)
        self.assertIn("  contents: read", text)
        self.assertIn("  pull-requests: read", text)
        self.assertNotIn("contents: write", text)
        self.assertNotIn("pull-requests: write", text)
        self.assertNotIn("SYNC_TOKEN", text)
        self.assertNotIn("scripts/merge-ready-prs.sh", text)


if __name__ == "__main__":
    unittest.main()
