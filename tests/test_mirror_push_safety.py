"""Static safety regressions for provider mirror push scripts."""

from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
OSP_MIRROR = ROOT / "scripts" / "mirror-to-osp.sh"
GITLAB_FORK_SYNC = ROOT / "scripts" / "sync-pieroproietti-gl-forks.sh"
DOLLAR = chr(36)


class MirrorPushSafetyTests(unittest.TestCase):
    def test_osp_mirror_does_not_use_destructive_mirror_push(self):
        source = OSP_MIRROR.read_text(encoding="utf-8")
        self.assertNotIn("git push --mirror", source)
        self.assertIn("'refs/heads/*:refs/heads/*'", source)
        self.assertIn("'refs/tags/*:refs/tags/*'", source)

    def test_gitlab_fork_sync_has_no_force_refspec(self):
        source = GITLAB_FORK_SYNC.read_text(encoding="utf-8")
        refspec = DOLLAR + "{ref}:" + DOLLAR + "{ref}"
        self.assertNotIn("+" + refspec, source)
        self.assertIn('"' + refspec + '"', source)
        self.assertIn("fast-forward-only", source)

    def test_gitlab_push_failures_are_not_silently_ignored(self):
        source = GITLAB_FORK_SYNC.read_text(encoding="utf-8")
        self.assertIn("tag_push_status=$?", source)
        self.assertIn("branch_push_status=$?", source)
        self.assertIn("Tag push failed", source)
        self.assertIn("Fast-forward push rejected", source)
        self.assertIn("branch_push_failed=true", source)

    def test_gitlab_push_output_redacts_token_before_logging(self):
        source = GITLAB_FORK_SYNC.read_text(encoding="utf-8")
        self.assertIn("redact_push_output()", source)
        self.assertIn('content.replace(token, "***TOKEN***")', source)
        sed_expression = 'sed "s/' + DOLLAR + "{GITLAB_TOKEN}/***TOKEN***/g"
        self.assertNotIn(sed_expression, source)


if __name__ == "__main__":
    unittest.main()
