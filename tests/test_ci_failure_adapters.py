"""Tests for provider payload mapping into the CI audit contract."""
import importlib.util
import unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location("ci_failure_adapters",ROOT/"scripts"/"ci_failure_adapters.py")
adapters=importlib.util.module_from_spec(spec)
assert spec and spec.loader
spec.loader.exec_module(adapters)

class CIFailureAdapterTests(unittest.TestCase):
    def test_github_run_maps_exact_commit_and_job(self):
        rows=adapters.adapt_github_run(
            {"id":41,"run_attempt":2,"head_sha":"deadbeef","head_branch":"main","conclusion":"failure"},
            [{"id":9,"name":"unit tests","conclusion":"failure","logs_available":True,
              "failure_reason":"AssertionError expected 1"}],project="owner/repo")
        self.assertEqual(rows[0]["commit_sha"],"deadbeef")
        self.assertEqual(rows[0]["job_id"],9)
        self.assertEqual(rows[0]["attempt"],2)
        self.assertEqual(rows[0]["provider"],"github")
    def test_gitlab_pipeline_maps_sha_and_job(self):
        rows=adapters.adapt_gitlab_pipeline(
            {"id":51,"sha":"cafebabe","ref":"main","status":"failed"},
            [{"id":8,"name":"test","stage":"test","status":"failed","trace_available":True,"retried":True}],
            project="group/project")
        self.assertEqual(rows[0]["commit_sha"],"cafebabe")
        self.assertEqual(rows[0]["pipeline_id"],51)
        self.assertTrue(rows[0]["retried"])
        self.assertEqual(rows[0]["provider"],"gitlab")
    def test_missing_provider_payload_is_unavailable_not_empty(self):
        self.assertEqual(adapters.adapt_github_run(None,project="owner/repo")[0]["transport_status"],"unavailable")
        self.assertEqual(adapters.adapt_gitlab_pipeline(None,project="group/project")[0]["transport_status"],"unavailable")
    def test_empty_job_list_preserves_incomplete_pipeline_record(self):
        row=adapters.adapt_gitlab_pipeline({"id":1,"sha":"abc","status":"failed"},[],project="g/p")[0]
        self.assertFalse(row["evidence_complete"])
        self.assertEqual(row["failure_message"],"pipeline jobs unavailable or empty")

if __name__=="__main__": unittest.main()
