import importlib.util
import subprocess
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location(
    "audit_submodule_directory", ROOT / "scripts" / "audit-submodule-directory.py"
)
MODULE = importlib.util.module_from_spec(SPEC)
assert SPEC.loader
SPEC.loader.exec_module(MODULE)


def run(repo, *args):
    subprocess.run(["git", *args], cwd=repo, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)


class AuditSubmoduleDirectoryTests(unittest.TestCase):
    def make_repo(self, active=True, manifest_entry=True):
        temp = tempfile.TemporaryDirectory()
        repo = Path(temp.name)
        run(repo, "init", "-q")
        run(repo, "config", "user.email", "test@example.com")
        run(repo, "config", "user.name", "Test")
        (repo / "config").mkdir()
        (repo / "scripts").mkdir()
        (repo / "scripts" / "check.sh").write_text("#!/bin/sh\nexit 0\n")
        (repo / "vendor" / "demo").mkdir(parents=True)
        (repo / ".gitmodules").write_text(
            '[submodule "demo"]\n\tpath = vendor/demo\n'
            '\turl = https://github.com/example/demo.git\n'
        )
        manifest = "subtrees: []\nsubmodules:\n"
        if manifest_entry:
            manifest += (
                "  - name: demo\n    url: https://github.com/example/demo\n"
                "    path: vendor/demo\n"
            )
        (repo / "config" / "subtree-manifest.yml").write_text(manifest)
        run(repo, "add", ".")
        if active:
            run(repo, "update-index", "--add", "--cacheinfo", "160000," + "a" * 40 + ",vendor/demo")
        run(repo, "commit", "-qm", "fixture")
        return temp, repo

    def test_clean_manifest_gitmodules_and_gitlink_reconcile(self):
        temp, repo = self.make_repo()
        self.addCleanup(temp.cleanup)
        report = MODULE.audit(repo)
        self.assertEqual(report["status"], "clean")
        self.assertEqual(report["summary"]["gitlinks"], 1)
        self.assertTrue(report["read_only"])

    def test_declared_submodule_without_gitlink_is_blocked(self):
        temp, repo = self.make_repo(active=False)
        self.addCleanup(temp.cleanup)
        report = MODULE.audit(repo)
        self.assertEqual(report["status"], "blocked")
        self.assertIn("manifest_submodule_missing_gitlink", {x["code"] for x in report["findings"]})

    def test_gitlink_without_manifest_entry_is_blocked(self):
        temp, repo = self.make_repo(manifest_entry=False)
        self.addCleanup(temp.cleanup)
        report = MODULE.audit(repo)
        self.assertEqual(report["status"], "blocked")
        self.assertIn("gitlink_missing_manifest_entry", {x["code"] for x in report["findings"]})

    def test_directory_classification_is_explicitly_unassigned(self):
        temp, repo = self.make_repo()
        self.addCleanup(temp.cleanup)
        report = MODULE.audit(repo)
        records = {x["path"]: x for x in report["directories"]}
        self.assertEqual(records["scripts"]["classification"], "first_party_tooling")
        self.assertEqual(records["vendor"]["classification"], "vendored_or_imported")
        self.assertEqual(records["scripts"]["ownership"], "unassigned")
        self.assertEqual(records["vendor/demo"]["classification"], "vendored_or_imported")
        self.assertEqual(records["vendor/demo"]["ownership"], "unassigned")

    def test_url_normalization_preserves_case_sensitive_paths(self):
        self.assertEqual(
            MODULE.canonical_url("git@github.com:Example/Repo.git"),
            "https://github.com/Example/Repo",
        )
        self.assertEqual(
            MODULE.canonical_url("https://gitlab.example/Group/Repo.git"),
            "https://gitlab.example/Group/Repo",
        )
        self.assertNotEqual(
            MODULE.canonical_url("https://gitlab.example/Group/Repo.git"),
            MODULE.canonical_url("https://gitlab.example/group/repo.git"),
        )


if __name__ == "__main__":
    unittest.main()
