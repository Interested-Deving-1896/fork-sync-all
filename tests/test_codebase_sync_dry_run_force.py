"""Regression guard for the codebase-sync dry-run/force bypass.

The adapter's embedded Python dispatch block must return from dry-run before
constructing or sending a provider request. Force may choose a workflow,
but must never weaken the dry-run boundary.
"""
from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[1]
ADAPTER = ROOT / "fsa-api/core/adapters/codebase/sync.sh"


class CodebaseSyncDryRunForceTests(unittest.TestCase):
    def test_dry_run_guard_is_unconditional_and_precedes_provider_dispatch(self):
        source = ADAPTER.read_text(encoding="utf-8")
        python_block = source.split("python3 - << 'PYEOF'", 1)[1].split(
            "\nPYEOF", 1
        )[0]

        self.assertIn("if dry_run:", python_block)
        self.assertNotIn("if dry_run and not force:", python_block)
        self.assertNotIn("if dry_run and", python_block)

        dry_run_guard = python_block.index("if dry_run:")
        provider_request = python_block.index("urllib.request.Request(")
        self.assertLess(dry_run_guard, provider_request)

        dry_run_branch = python_block[dry_run_guard:provider_request]
        self.assertIn("result['action'] = 'dry_run'", dry_run_branch)
        self.assertIn("'would_dispatch'", dry_run_branch)

    def test_force_only_selects_a_workflow_before_the_dry_run_guard(self):
        source = ADAPTER.read_text(encoding="utf-8")
        python_block = source.split("python3 - << 'PYEOF'", 1)[1].split(
            "\nPYEOF", 1
        )[0]

        force_branch = python_block.index("if force:")
        dry_run_guard = python_block.index("if dry_run:")
        self.assertLess(force_branch, dry_run_guard)
        self.assertIn("wf_file = 'critical-deploy-gitlab.yml'", python_block)
        self.assertIn("if dry_run:", python_block)

    def test_runtime_values_and_credentials_use_quoted_heredoc_environment(self):
        source = ADAPTER.read_text(encoding="utf-8")
        self.assertIn("python3 - << 'PYEOF'", source)
        self.assertIn(
            'DRY_RUN="$DRY_RUN" FORCE="$FORCE" NODE_POSITION="$NODE_POSITION" '
            'GH_TOKEN="${GH_TOKEN:-}" FSA_REPO="${FSA_REPO:-}" FSA_ROOT="$_FSA_ROOT"',
            source,
        )
        python_block = source.split("python3 - << 'PYEOF'", 1)[1].split(
            "\nPYEOF", 1
        )[0]
        for variable in (
            "DRY_RUN", "FORCE", "NODE_POSITION", "GH_TOKEN",
            "GITLAB_TOKEN", "FSA_REPO", "FSA_ROOT",
        ):
            self.assertIn(f"os.environ.get('{variable}'", python_block)
        self.assertNotIn("${", python_block)
        self.assertNotIn("gh_token      = '${GH_TOKEN}'", python_block)


if __name__ == "__main__":
    unittest.main()
