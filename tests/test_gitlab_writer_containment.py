import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class GitLabWriterContainmentTests(unittest.TestCase):
    def read(self, path):
        return (ROOT / path).read_text(encoding="utf-8")

    def test_critical_deploy_defaults_to_dry_run_and_requires_two_flags(self):
        script = self.read("scripts/critical-deploy-gitlab.sh")
        self.assertIn('DRY_RUN="${DRY_RUN:-true}"', script)
        self.assertIn('FSA_GITLAB_WRITES_ENABLED', script)
        self.assertIn('FSA_GITLAB_CRITICAL_APPLY', script)

    def test_mirror_scripts_require_explicit_writer_enablement(self):
        for path in ("scripts/sync-kde-groups-mirrors.sh", "scripts/sync-kde-neon-mirrors.sh"):
            with self.subTest(path=path):
                script = self.read(path)
                self.assertIn('FSA_GITLAB_WRITES_ENABLED:-false', script)
                self.assertIn("Refusing GitLab mirror writes", script)

    def test_initial_mirror_requires_explicit_writer_enablement(self):
        script = self.read("scripts/init-kde-groups-mirror.py")
        self.assertIn('FSA_GITLAB_WRITES_ENABLED', script)
        self.assertIn("Refusing GitLab project creation/ref pushes", script)

    def test_maintenance_scripts_default_to_dry_run_and_require_apply(self):
        for path in ("scripts/provision-maintenance.sh", "scripts/org-storage-maintenance.sh"):
            with self.subTest(path=path):
                script = self.read(path)
                self.assertIn('DRY_RUN="${DRY_RUN:-true}"', script)
                self.assertIn('FSA_GITLAB_WRITES_ENABLED:-false', script)
                self.assertIn('MAINTENANCE_APPLY:-false', script)

    def test_ci_storage_apply_rule_has_no_unprotected_write_path(self):
        ci = self.read(".gitlab-ci.yml")
        self.assertIn('$MAINTENANCE_APPLY == "true" && $FSA_GITLAB_WRITES_ENABLED == "true" && $DRY_RUN == "false"', ci)
        self.assertIn('DRY_RUN: "true"', ci)


if __name__ == "__main__":
    unittest.main()
