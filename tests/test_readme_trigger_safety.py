"""Safety regression tests for the README batch dispatcher."""

from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "trigger-readme-update.sh"
UPDATER = ROOT / "scripts" / "update-readmes.sh"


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

    def test_static_readme_migration_requires_explicit_opt_in(self):
        source = UPDATER.read_text(encoding="utf-8")
        guard = 'if [[ "$FORCE_REWRITE" != "true" ]]; then'
        self.assertIn(guard, source)
        guard_position = source.index(guard)
        rewrite_position = source.index('updated_content=$(rewrite_readme', guard_position)
        self.assertLess(guard_position, rewrite_position)
        self.assertIn('report_repo "$repo" "NEEDS REVIEW"', source[guard_position:rewrite_position])


if __name__ == "__main__":
    unittest.main()
