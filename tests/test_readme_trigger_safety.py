"""Safety regression tests for the README batch dispatcher."""

from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "trigger-readme-update.sh"


class ReadmeTriggerSafetyTests(unittest.TestCase):
    def test_force_rewrite_is_opt_in(self):
        source = SCRIPT.read_text(encoding="utf-8")
        self.assertIn('FORCE_REWRITE="false"', source)
        self.assertIn('--force-rewrite', source)
        self.assertIn("'force_rewrite': sys.argv[3]", source)
        self.assertNotIn("'force_rewrite': 'true'", source)

    def test_dry_run_does_not_dispatch(self):
        source = SCRIPT.read_text(encoding="utf-8")
        dry_run_branch = source.index('if [[ "$DRY_RUN" == "true" ]]; then')
        dispatch = source.index('"/repos/${OWNER}/${REPO}/actions/workflows/${WORKFLOW}/dispatches"')
        else_branch = source.index("else", dry_run_branch)
        self.assertLess(dry_run_branch, else_branch)
        self.assertLess(else_branch, dispatch)
        self.assertIn("[DRY_RUN] Would dispatch payload", source)

    def test_help_documents_safe_defaults(self):
        source = SCRIPT.read_text(encoding="utf-8")
        self.assertIn("without forcing static README migration", source)
        self.assertIn("do not call workflow_dispatch", source)


if __name__ == "__main__":
    unittest.main()
