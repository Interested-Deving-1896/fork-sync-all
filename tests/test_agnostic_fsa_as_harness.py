import tempfile
import unittest
from pathlib import Path

from scripts.agnostic_fsa_as_harness import FSAHarnessError, run_fsa_harness, validate_fsa_manifest

SHA = "a" * 40


def manifest():
    return {
        "schema_id": "org.fsa.agnostic-fsa-as-harness",
        "schema_version": "1.0.0",
        "fsa_revision": SHA,
        "harness": {
            "schema_id": "org.fsa.agnostic-harness",
            "schema_version": "1.0.0",
            "harness_id": "unit-contract",
            "component": {"repository": "Interested-Deving-1896/fork-sync-all", "revision": SHA},
            "workspace": ".",
            "steps": [{"id": "smoke", "argv": ["python3", "-m", "unittest", "-h"], "timeout_seconds": 10}],
        },
    }


class FSAAsHarnessTests(unittest.TestCase):
    def test_default_is_plan_only_and_pins_fsa_revision(self):
        with tempfile.TemporaryDirectory() as tmp:
            report = run_fsa_harness(manifest(), Path(tmp))
        self.assertEqual(report["engine"], "agnostic-fsa-as-harness")
        self.assertEqual(report["status"], "planned")
        self.assertEqual(report["target"]["revision"], SHA)
        self.assertFalse(report["execution"]["provider_writes"])
        self.assertFalse(report["execution"]["authorization_bypass"])

    def test_explicit_execution_runs_local_validation(self):
        with tempfile.TemporaryDirectory() as tmp:
            report = run_fsa_harness(manifest(), Path(tmp), execute=True)
        self.assertEqual(report["status"], "passed")
        self.assertEqual(report["harness_report"]["results"][0]["status"], "passed")

    def test_rejects_non_fsa_repository(self):
        bad = manifest()
        bad["harness"]["component"]["repository"] = "other/project"
        with self.assertRaises(FSAHarnessError):
            validate_fsa_manifest(bad)

    def test_rejects_revision_mismatch(self):
        bad = manifest()
        bad["harness"]["component"]["revision"] = "b" * 40
        with self.assertRaises(FSAHarnessError):
            validate_fsa_manifest(bad)

    def test_rejects_mutable_fsa_revision(self):
        bad = manifest()
        bad["fsa_revision"] = "main"
        with self.assertRaises(FSAHarnessError):
            validate_fsa_manifest(bad)


if __name__ == "__main__":
    unittest.main()
