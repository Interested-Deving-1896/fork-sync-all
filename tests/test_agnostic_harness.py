import tempfile
import unittest
from pathlib import Path
from scripts.agnostic_harness import HarnessError, run_harness, validate_manifest

SHA = "a" * 40

def manifest(argv=None):
    return {"schema_id":"org.fsa.agnostic-harness","schema_version":"1.0.0",
            "harness_id":"unit-contract","component":{"repository":"owner/repo","revision":SHA},
            "workspace":".","steps":[{"id":"smoke","argv":argv or ["python3","-c","print('ok')"],
                                      "timeout_seconds":5,"expected_exit_code":0}]}

class AgnosticHarnessTests(unittest.TestCase):
    def test_default_is_plan_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            report=run_harness(manifest(),Path(tmp))
        self.assertEqual(report["mode"],"plan")
        self.assertEqual(report["results"][0]["status"],"planned")
        self.assertFalse(report["execution"]["provider_writes"])

    def test_executes_allowlisted_argv_without_shell(self):
        with tempfile.TemporaryDirectory() as tmp:
            report=run_harness(manifest(),Path(tmp),execute=True)
        self.assertEqual(report["results"][0]["status"],"passed")
        self.assertIn("ok",report["results"][0]["output"])

    def test_rejects_shell_and_unallowlisted_executables(self):
        bad=manifest(["sh","-c","echo unsafe"])
        with self.assertRaises(HarnessError): validate_manifest(bad)

    def test_requires_immutable_component_revision(self):
        bad=manifest(); bad["component"]["revision"]="main"
        with self.assertRaises(HarnessError): validate_manifest(bad)

    def test_rejects_duplicate_step_ids(self):
        bad=manifest(); bad["steps"].append(dict(bad["steps"][0]))
        with self.assertRaises(HarnessError): validate_manifest(bad)

if __name__=="__main__": unittest.main()
