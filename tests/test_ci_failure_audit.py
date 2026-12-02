"""Contract tests for the read-only CI Failure Audit & Resolver Engine."""
import importlib.util, json, subprocess, sys, unittest
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "ci_failure_audit.py"
SCHEMA = ROOT / "schema" / "ci-failure-audit-record.schema.json"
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
    def test_unknown_and_missing_terminal_states_are_not_a_pass(self):
        report = engine.audit({"records":[
            {"provider":"github","project":"a/b","status":"completed"},
            {"provider":"gitlab","project":"a/b"},
            {"provider":"github","project":"a/b","status":"mystery","conclusion":"mystery"}]})
        self.assertTrue(all(r["failure_class"] == "not_verified" for r in report["records"]))
        self.assertEqual(report["summary"]["failures_or_collection_errors"],0)
    def test_nonpassing_state_overrides_conflicting_success(self):
        report = engine.audit({"records":[
            {"provider":"github","project":"a/b","status":"skipped","conclusion":"success"},
            {"provider":"gitlab","project":"a/b","status":"cancelled","conclusion":"success"}]})
        self.assertEqual(report["records"][0]["failure_class"],"not_verified")
        self.assertEqual(report["records"][1]["failure_class"],"timeout_or_cancellation")
    def test_explicit_success_is_the_only_non_failure_terminal_class(self):
        report = engine.audit({"records":[
            {"provider":"github","project":"a/b","status":"completed","conclusion":"success"},
            {"provider":"gitlab","project":"a/b","status":"success"}]})
        self.assertTrue(all(r["failure_class"] == "not_a_failure" for r in report["records"]))
    def test_repeated_failures_correlate_without_dropping_occurrences(self):
        base={"provider":"github","project":"org/repo","commit_sha":"abc","job_name":"unit","conclusion":"failure","failure_message":"AssertionError expected 2"}
        report=engine.audit({"records":[base,dict(base,pipeline_id=2)]})
        self.assertEqual(report["summary"]["distinct_incidents"],1)
        self.assertEqual(report["incidents"][0]["occurrences"],2)
        self.assertEqual(len(report["records"]),2)
    def test_secret_redaction_covers_common_token_formats(self):
        secrets = [
            "TOKEN=ghp_" + "abcdefghijklmnopqrstuvwxyz1234567890",
            "Authorization: Bearer " + "abcdefghijklmnopqrstuvwxyz012345",
            "github_pat_" + "abcdefghijklmnopqrstuvwxyz0123456789",
            "glpat-" + "abcdefghijklmnopqr",
            "xo" + "xb-" + "1234567890-abcdefghijklmnop",
            "aws_secret_access_key=" + "abcdefghijklmnopqrstuvwxyz0123456789ABCD",
            "eyJabcdefgh.abcdefgh.abcdefgh",
        ]
        for secret in secrets:
            cleaned=engine.redact(secret)
            self.assertNotIn(secret, cleaned)
            self.assertIn("[REDACTED]", cleaned)
        nested=engine.redact({"log":["TOKEN=ghp_" + "abcdefghijklmnopqrstuvwxyz1234567890"]})
        self.assertIn("[REDACTED]", nested["log"][0])
    def test_attempt_and_retry_provenance_is_preserved(self):
        report=engine.audit({"records":[
            {"provider":"github","project":"o/r","pipeline_id":4,"job_id":9,"attempt":2,"status":"failure"},
            {"provider":"gitlab","project":"g/p","pipeline_id":8,"job_id":3,"retried":True,"status":"failed"}
        ]})
        self.assertEqual(report["records"][0]["attempt"],2)
        self.assertTrue(report["records"][1]["retried"])

    def test_schema_requires_explicit_transport_and_completeness(self):
        schema=json.loads(SCHEMA.read_text(encoding="utf-8"))
        self.assertTrue({"provider","project","transport_status","evidence_complete"}.issubset(set(schema["required"])))
        self.assertIn("attempt",schema["properties"])
        self.assertIn("retried",schema["properties"])
        self.assertEqual(set(schema["properties"]["transport_status"]["enum"]),{"available","partial","unavailable"})
    def test_invalid_input_fails_closed(self):
        with self.assertRaises(ValueError): engine.audit({"records":{}})
    def test_cli_outputs_json(self):
        proc=subprocess.run([sys.executable,str(SCRIPT)],input=json.dumps({"records":[]}),text=True,capture_output=True)
        self.assertEqual(proc.returncode,0,proc.stderr)
        self.assertEqual(json.loads(proc.stdout)["summary"]["records"],0)

if __name__ == "__main__": unittest.main()
