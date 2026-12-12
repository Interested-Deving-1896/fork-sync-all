"""Regression guards for the monorepo import writer's fail-closed behaviour."""
from pathlib import Path
import subprocess
import unittest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "merge-to-monorepo.sh"


class TestMergeToMonorepoSafety(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.text = SCRIPT.read_text(encoding="utf-8")

    def test_script_has_valid_bash_syntax(self):
        result = subprocess.run(["bash", "-n", str(SCRIPT)], capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_user_owned_repository_uses_authenticated_user_endpoint(self):
        self.assertIn('create_endpoint="${GH_API}/user/repos"', self.text)
        self.assertIn('create_endpoint="${GH_API}/orgs/${MONOREPO_OWNER}/repos"', self.text)
        self.assertIn('gh_api GET "${GH_API}/user"', self.text)
        self.assertIn("Target owner", self.text)

    def test_history_rewrite_failure_is_not_ignored(self):
        self.assertIn("History rewrite failed for", self.text)
        self.assertIn('if ! git -C "$work_dir" filter-repo', self.text)

    def test_source_default_branch_is_captured_before_filtering(self):
        self.assertIn("refs/remotes/origin/HEAD", self.text)
        self.assertIn('src_branch="$5"', self.text)
        self.assertIn('.default-branch', self.text)

    def test_nparent_requires_every_source_fetch(self):
        self.assertIn("N-parent preflight did not fetch every source", self.text)

    def test_empty_source_list_is_rejected_before_destination_setup(self):
        self.assertIn("No valid source repository entries were supplied", self.text)
        self.assertLess(self.text.index("No valid source repository entries were supplied"), self.text.index('setup_monorepo "$mono_dir"'))

    def test_lfs_transfer_and_integrity_are_mandatory_when_requested(self):
        self.assertIn('git -C "$work_dir" lfs fetch --all', self.text)
        self.assertIn('git -C "$work_dir" lfs fsck', self.text)
        self.assertNotIn('git -C "$work_dir" lfs fetch --all 2>/dev/null || true', self.text)

    def test_merge_conflicts_do_not_use_ours_strategy(self):
        self.assertNotIn("-s ours", self.text)
        self.assertIn("refusing an implicit ours-strategy merge", self.text)

    def test_partial_import_is_rejected_before_push(self):
        self.assertIn('if (( failed > 0 || merged != total )); then', self.text)
        self.assertIn("destination was not pushed", self.text)

    def test_destination_push_is_fast_forward_only(self):
        push_section = self.text.split("# Ordinary fast-forward push only.", 1)[1].split('echo ""', 1)[0]
        self.assertNotIn("--force", push_section)
        self.assertNotIn("--force-with-lease", push_section)
        self.assertIn("Fast-forward push rejected", self.text)

    def test_source_fetch_errors_are_not_ignored(self):
        self.assertNotIn('git -C "$mono_dir" fetch "$remote_name" --tags 2>/dev/null || true', self.text)
        self.assertIn("Could not fetch source history", self.text)
        self.assertIn("Fetch failed for ${url}", self.text)

    def test_nparent_tree_and_commit_writes_fail_closed(self):
        self.assertIn("Could not write composed tree", self.text)
        self.assertIn("Could not create N-parent merge commit", self.text)
        self.assertIn("Could not update target branch ref", self.text)

    def test_requested_target_branch_must_be_selected(self):
        self.assertIn("Could not create target branch ${MONOREPO_BRANCH}", self.text)
        self.assertIn("Could not checkout target branch ${MONOREPO_BRANCH}", self.text)

    def test_new_monorepo_requests_sha256_native_object_format(self):
        self.assertIn('hash_algorithm', self.text)
        self.assertIn('sha256', self.text)

    def test_source_and_destination_native_formats_must_match(self):
        self.assertIn('source_format=$(git_repo_object_format "$work_dir")', self.text)
        self.assertIn('target_format=$(git_repo_object_format "$mono_dir")', self.text)
        self.assertIn('Native object-format mismatch:', self.text)
        self.assertIn('refusing import', self.text)


if __name__ == "__main__":
    unittest.main()
