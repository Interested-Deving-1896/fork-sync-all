"""Contract tests for the read-only CI Failure Audit & Resolver Engine."""
import importlib.util, json, subprocess, sys, unittest
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "ci_failure_audit.py"
spec = importlib.util.spec_from_file_location("ci_failure_audit", SCRIPT)
engine = importlib.util.module_from_spec(spec)
assert spec and spec.loader
spec.loader.exec_module(engine)

class CIFailureAuditTests(unittest.TestCase):
    def test_provider_records_normalize_and_classify(self):
        report = engine.audit({"records": [
            {"provider":"github","project":"org/repo","conclusion":"failure","failure_message":"AssertionError expected 2"},
            {"provider":"gitlab","project":"group/project","status":"failed","failure_message":"dependency resolution failed"}]})
        self.assertEqual({r["failure_class"] for r in report["records"]},
                         {"test_or_source_regression","dependency_or_toolchain"})
        self.assertFalse(report["mutation_performed"])
    def test_transport_failure_is_not_empty_success(self):
        report = engine.audit({"records":[{"provider":"github","project":"a/b","transport_status":"unavailable"}]})
        self.assertEqual(report["records"][0]["failure_class"],"evidence_collection_failure")
        self.assertEqual(report["records"][0]["evidence_state"],"unavailable")
    def test_partial_evidence_remains_incomplete(self):
        report = engine.audit({"records":[{"provider":"gitlab","project":"a/b","status":"failed","transport_status":"partial"}]})
        self.assertEqual(report["records"][0]["evidence_state"],"incomplete")
        self.assertEqual(report["records"][0]["failure_class"],"unknown_or_mixed")
    def test_skipped_and_cancelled_are_not_verified_as_success(self):
        report = engine.audit({"records":[
            {"provider":"github","project":"a/b","conclusion":"skipped"},
            {"provider":"github","project":"a/b","conclusion":"cancelled","failure_message":"cancelled by user"}]})
        self.assertEqual(report["records"][0]["failure_class"],"not_verified")
        self.assertEqual(report["records"][1]["failure_class"],"timeout_or_cancellation")
    def test_repeated_failures_correlate_without_dropping_occurrences(self):
        base={"provider":"github","project":"org/repo","commit_sha":"abc","job_name":"unit","conclusion":"failure","failure_message":"AssertionError expected 2"}
        report=engine.audit({"records":[base,dict(base,pipeline_id=2)]})
        self.assertEqual(report["summary"]["distinct_incidents"],1)
        self.assertEqual(report["incidents"][0]["occurrences"],2)
        self.assertEqual(len(report["records"]),2)
    def test_secret_redaction(self):
        report=engine.audit({"records":[{"provider":"github","project":"a/b","status":"failed","failure_message":"TOKEN=ghp_abcdefghijklmnopqrstuvwxyz1234567890"}]})
        message=report["records"][0]["failure_message"]
        self.assertNotIn("ghp_",message); self.assertIn("[REDACTED]",message)
    def test_invalid_input_fails_closed(self):
        with self.assertRaises(ValueError): engine.audit({"records":{}})
    def test_cli_outputs_json(self):
        proc=subprocess.run([sys.executable,str(SCRIPT)],input=json.dumps({"records":[]}),text=True,capture_output=True)
        self.assertEqual(proc.returncode,0,proc.stderr)
        self.assertEqual(json.loads(proc.stdout)["summary"]["records"],0)

if __name__ == "__main__": unittest.main()
