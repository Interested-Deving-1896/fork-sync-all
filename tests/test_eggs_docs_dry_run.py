from pathlib import Path
import subprocess
import unittest


ROOT = Path(__file__).resolve().parents[1]


class EggsDocsDryRunTests(unittest.TestCase):
    def test_workflow_defaults_and_automatic_events_are_read_only(self):
        workflow = (ROOT / ".github/workflows/sync-eggs-docs-to-book.yml").read_text()
        self.assertIn("default: true", workflow)
        self.assertIn("github.event_name != 'workflow_dispatch'", workflow)
        self.assertIn("env.DRY_RUN == 'false'", workflow)
        self.assertIn("env.DRY_RUN == 'true'", workflow)

    def test_gitlab_script_fails_closed_and_guards_push(self):
        script = (ROOT / "scripts/sync-eggs-docs-to-book.sh").read_text()
        self.assertIn('DRY_RUN_RAW="${DRY_RUN:-true}"', script)
        self.assertIn("Invalid DRY_RUN value", script)
        self.assertIn('if [[ "$DRY_RUN" == "true" ]]; then', script)
        self.assertIn("no push to penguins-eggs-book", script)

    def test_script_shell_syntax(self):
        subprocess.run(["bash", "-n", str(ROOT / "scripts/sync-eggs-docs-to-book.sh")], check=True)


if __name__ == "__main__":
    unittest.main()
