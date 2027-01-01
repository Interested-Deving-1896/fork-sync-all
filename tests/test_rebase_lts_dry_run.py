from pathlib import Path
import subprocess
import unittest


ROOT = Path(__file__).resolve().parents[1]


class RebaseLTSDryRunTests(unittest.TestCase):
    def test_workflow_defaults_to_dry_run_for_manual_and_automatic_events(self):
        workflow = (ROOT / ".github/workflows/rebase-lts.yml").read_text()
        self.assertIn("dry_run:", workflow)
        self.assertIn("type: boolean", workflow)
        self.assertIn("default: true", workflow)
        self.assertIn("github.event_name != 'workflow_dispatch'", workflow)
        self.assertIn("inputs.dry_run == true", workflow)

    def test_script_fails_closed_and_rejects_unknown_values(self):
        script = (ROOT / "scripts/rebase-lts.sh").read_text()
        self.assertIn('DRY_RUN_RAW="${DRY_RUN:-true}"', script)
        self.assertIn("true|1|yes) DRY_RUN=true", script)
        self.assertIn("false|0|no) DRY_RUN=false", script)
        self.assertIn("Invalid DRY_RUN value", script)

    def test_all_provider_write_paths_are_gated(self):
        script = (ROOT / "scripts/rebase-lts.sh").read_text()
        self.assertIn('if [[ "$DRY_RUN" == "true" ]]; then\n  echo "  DRY_RUN=true: skipping merge-upstream API write."', script)
        self.assertIn('if [[ "$DRY_RUN" == "true" ]]; then\n        echo "  DRY_RUN=true: would update remote', script)
        self.assertIn('if [[ "$DRY_RUN" == "true" ]]; then\n  echo "  DRY_RUN=true: would force-update ${FEATURE_BRANCH}', script)
        self.assertIn('if [[ "$DRY_RUN" == "true" ]]; then\n  echo "  DRY_RUN=true: would force-update ${LTS_BRANCH}', script)

    def test_shell_syntax(self):
        subprocess.run(["bash", "-n", str(ROOT / "scripts/rebase-lts.sh")], check=True)


if __name__ == "__main__":
    unittest.main()
