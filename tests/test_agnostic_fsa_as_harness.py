import subprocess
import tempfile
import unittest
from pathlib import Path

from scripts.agnostic_fsa_as_harness import FSAHarnessError, run_fsa_harness, validate_fsa_manifest


def make_checkout(root: Path) -> str:
    root.mkdir(parents=True, exist_ok=True)
    subprocess.run(["git", "init", "-q", str(root)], check=True)
    subprocess.run(["git", "-C", str(root), "config", "user.email", "fsa-harness@example.invalid"], check=True)
    subprocess.run(["git", "-C", str(root), "config", "user.name", "FSA Harness Tests"], check=True)
    (root / "fixture.txt").write_text("fixture\n", encoding="utf-8")
    subprocess.run(["git", "-C", str(root), "add", "fixture.txt"], check=True)
    subprocess.run(["git", "-C", str(root), "commit", "-qm", "fixture"], check=True)
    return subprocess.check_output(
        ["git", "-C", str(root), "rev-parse", "HEAD"], text=True
    ).strip()


def manifest(revision: str):
    return {
        "schema_id": "org.fsa.agnostic-fsa-as-harness",
        "schema_version": "1.0.0",
        "fsa_revision": revision,
        "harness": {
            "schema_id": "org.fsa.agnostic-harness",
            "schema_version": "1.0.0",
            "harness_id": "unit-contract",
            "component": {"repository": "Interested-Deving-1896/fork-sync-all", "revision": revision},
            "workspace": ".",
            "steps": [{"id": "smoke", "argv": ["python3", "-m", "unittest", "-h"], "timeout_seconds": 10}],
        },
    }


class FSAAsHarnessTests(unittest.TestCase):
    def test_default_is_plan_only_and_verifies_fsa_checkout_head(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "fsa"
            revision = make_checkout(root)
            report = run_fsa_harness(manifest(revision), root)
        self.assertEqual(report["engine"], "agnostic-fsa-as-harness")
        self.assertEqual(report["status"], "planned")
        self.assertEqual(report["target"]["revision"], revision)
        self.assertEqual(report["target"]["verified_checkout_head"], revision)
        self.assertTrue(report["target"]["checkout_revision_verified"])
        self.assertFalse(report["execution"]["provider_writes"])
        self.assertFalse(report["execution"]["authorization_bypass"])

    def test_explicit_execution_runs_local_validation(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "fsa"
            revision = make_checkout(root)
            report = run_fsa_harness(manifest(revision), root, execute=True)
        self.assertEqual(report["status"], "passed")
        self.assertEqual(report["harness_report"]["results"][0]["status"], "passed")

    def test_rejects_non_fsa_repository(self):
        bad = manifest("a" * 40)
        bad["harness"]["component"]["repository"] = "other/project"
        with self.assertRaises(FSAHarnessError):
            validate_fsa_manifest(bad)

    def test_rejects_revision_mismatch(self):
        bad = manifest("a" * 40)
        bad["harness"]["component"]["revision"] = "b" * 40
        with self.assertRaises(FSAHarnessError):
            validate_fsa_manifest(bad)

    def test_rejects_mutable_fsa_revision(self):
        bad = manifest("a" * 40)
        bad["fsa_revision"] = "main"
        with self.assertRaises(FSAHarnessError):
            validate_fsa_manifest(bad)

    def test_rejects_checkout_head_mismatch(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "fsa"
            make_checkout(root)
            with self.assertRaisesRegex(FSAHarnessError, "does not match"):
                run_fsa_harness(manifest("a" * 40), root)

    def test_rejects_non_git_workspace(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaisesRegex(FSAHarnessError, "Git checkout"):
                run_fsa_harness(manifest("a" * 40), Path(tmp))


if __name__ == "__main__":
    unittest.main()
