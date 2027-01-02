from pathlib import Path
import subprocess
import unittest

ROOT = Path(__file__).resolve().parents[1]


class AdditionalWriterContainmentTests(unittest.TestCase):
    def test_generic_adapter_writers_fail_closed(self):
        source = (ROOT / "fsa-api/core/lib/fsa-adapter.sh").read_text()
        self.assertIn('fsa_api_write_denied "POST"', source)
        self.assertIn('fsa_api_write_denied "PATCH"', source)
        self.assertIn('fsa_api_write_denied "DELETE"', source)
        self.assertIn('fsa_api_write_denied "GRAPHQL MUTATION"', source)

    def test_docs_dispatch_is_disabled_before_provider_write(self):
        source = (ROOT / "fsa-api/core/adapters/docs/dispatch.sh").read_text()
        self.assertIn("workflow dispatch is disabled", source)
        self.assertRegex(source, r'fsa_error "workflow dispatch is disabled until operation-bound #1011 authorization is enforced" 403\nexit 1')
        self.assertNotIn("fsa_api_post", source)

    def test_rate_limit_workflow_is_read_only_and_unscheduled(self):
        source = (ROOT / ".github/workflows/rate-limit-rerun.yml").read_text()
        self.assertNotIn("schedule:", source)
        self.assertIn("actions: read", source)
        self.assertNotIn("actions: write", source)
        self.assertNotIn("secrets.SYNC_TOKEN", source)
        self.assertIn('DRY_RUN: "true"', source)

    def test_legacy_bugzilla_sync_is_forced_plan_only_until_1011_authorization(self):
        source = (ROOT / "scripts/sync-to-bugzilla.sh").read_text()
        workflow = (ROOT / ".github/workflows/sync-to-bugzilla.yml").read_text()
        self.assertIn('DRY_RUN="true"', source)
        self.assertIn('export BZ_DRY_RUN="$DRY_RUN"', source)
        self.assertIn("Live Bugzilla writes are blocked until operation-bound #1011 authorization is integrated", source)
        self.assertLess(source.index('DRY_RUN="true"'), source.index("process_pr()"))
        self.assertIn('BZ_DRY_RUN: "true"', workflow)
        self.assertNotIn("inputs.dry_run", workflow)

    def test_bugzilla_sync_shell_syntax(self):
        result = subprocess.run(
            ["bash", "-n", str(ROOT / "scripts/sync-to-bugzilla.sh")],
            capture_output=True, text=True, check=False,
        )
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_rate_limit_script_cannot_enable_live_dispatch(self):
        source = (ROOT / "scripts/rerun-after-rate-limit.sh").read_text()
        self.assertIn('DRY_RUN="${DRY_RUN:-true}"', source)
        self.assertIn('if [[ "$DRY_RUN" != "true" ]]', source)
        self.assertNotIn("gh_post", source)


if __name__ == "__main__":
    unittest.main()
