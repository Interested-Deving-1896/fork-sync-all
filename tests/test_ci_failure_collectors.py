"""Offline tests for bounded read-only provider collectors."""
import importlib.util
import json
import unittest
import sys
import io
from contextlib import redirect_stderr
from unittest import mock
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
spec=importlib.util.spec_from_file_location("ci_failure_collectors",ROOT/"scripts"/"ci_failure_collectors.py")
collectors=importlib.util.module_from_spec(spec)
assert spec and spec.loader
spec.loader.exec_module(collectors)

class FakeHeaders(dict):
    def items(self):
        return super().items()

class FakeResponse:
    status=200
    def __init__(self, body, headers=None):
        self.body=json.dumps(body).encode()
        self.headers=FakeHeaders(headers or {})
    def read(self, size=-1):
        return self.body[:size]
    def __enter__(self): return self
    def __exit__(self,*args): return False

class FakeOpener:
    def __init__(self, responses): self.responses=list(responses); self.urls=[]
    def open(self, request, timeout=0):
        self.urls.append(request.full_url)
        item=self.responses.pop(0)
        if isinstance(item, Exception): raise item
        return FakeResponse(item[0],item[1])

class CollectorTests(unittest.TestCase):
    def test_github_collects_exact_sha_and_marks_missing_logs_partial(self):
        opener=FakeOpener([
            ({"workflow_runs":[{"id":4,"run_attempt":1,"head_sha":"deadbeef","head_branch":"main","conclusion":"failure"}]},{}),
            ({"jobs":[{"id":9,"name":"unit","status":"completed","conclusion":"failure","html_url":"https://github.com/o/r/actions/runs/4/job/9"}]},{}),
        ])
        client=collectors.ReadOnlyClient("github","test-token",opener=opener)
        result=collectors.collect_github("o/r",client)
        self.assertEqual(result["records"][0]["commit_sha"],"deadbeef")
        self.assertFalse(result["records"][0]["evidence_complete"])
        self.assertEqual(result["records"][0]["transport_status"],"available")
        self.assertEqual(len(opener.urls),2)
        self.assertNotIn("test-token",str(result))

    def test_github_collects_each_bounded_run_attempt(self):
        opener=FakeOpener([
            ({"workflow_runs":[{"id":4,"run_attempt":2,"head_sha":"deadbeef","conclusion":"failure"}]},{}),
            ({"jobs":[{"id":8,"name":"unit-attempt-1","conclusion":"failure"}]},{}),
            ({"jobs":[{"id":9,"name":"unit-attempt-2","conclusion":"failure"}]},{}),
        ])
        result=collectors.collect_github("o/r",collectors.ReadOnlyClient("github","x",opener=opener))
        self.assertEqual([r["attempt"] for r in result["records"]],[1,2])
        self.assertEqual([r["job_id"] for r in result["records"]],[8,9])

    def test_github_api_outage_is_unavailable_not_empty_success(self):
        opener=FakeOpener([collectors.urllib.error.HTTPError("https://api.github.com",503,"down",{},None)])
        result=collectors.collect_github("o/r",collectors.ReadOnlyClient("github","x",opener=opener))
        self.assertEqual(result["transport_status"],"unavailable")
        self.assertEqual(result["records"][0]["transport_status"],"unavailable")

    def test_gitlab_collects_pipeline_jobs_and_failed_test_report(self):
        opener=FakeOpener([
            ([{"id":12,"sha":"cafebabe","ref":"main","status":"failed","web_url":"https://gitlab.com/g/p/-/pipelines/12"}],{}),
            ([{"id":3,"name":"tests","stage":"test","status":"failed","web_url":"https://gitlab.com/g/p/-/jobs/3"}],{}),
            ({"test_suites":[{"name":"unit","test_cases":[{"name":"test_a","status":"failed","failure_message":"assertion failed"}]}]},{}),
        ])
        result=collectors.collect_gitlab("g/p",collectors.ReadOnlyClient("gitlab","x",opener=opener))
        test_rows=[r for r in result["records"] if r.get("job_name","").startswith("test-report:")]
        self.assertEqual(test_rows[0]["commit_sha"],"cafebabe")
        self.assertEqual(test_rows[0]["step_name"],"test_a")
        self.assertEqual(test_rows[0]["failure_message"],"assertion failed")

    def test_pagination_cap_is_partial(self):
        opener=FakeOpener([
            ({"workflow_runs":[{"id":1,"head_sha":"a"}]},{"link":'<https://api.github.com/next>; rel="next"'}),
            ({"workflow_runs":[{"id":2,"head_sha":"b"}]},{"link":'<https://api.github.com/next2>; rel="next"'}),
            ({"jobs":[]},{}),
            ({"jobs":[]},{}),
        ])
        result=collectors.collect_github("o/r",collectors.ReadOnlyClient("github","x",opener=opener),max_pages=2)
        self.assertEqual(result["transport_status"],"partial")

    def test_no_github_jobs_keeps_evidence_partial(self):
        opener=FakeOpener([
            ({"workflow_runs":[{"id":4,"head_sha":"deadbeef","conclusion":"failure"}]},{}),
            ({"jobs":[]},{}),
        ])
        result=collectors.collect_github("o/r",collectors.ReadOnlyClient("github","x",opener=opener))
        self.assertEqual(result["transport_status"],"partial")
        self.assertFalse(result["records"][0]["evidence_complete"])

    def test_no_gitlab_jobs_keeps_evidence_partial(self):
        opener=FakeOpener([
            ([{"id":12,"sha":"cafebabe","ref":"main","status":"failed"}],{}),
            ([],{}),
            ({"test_suites":[]},{}),
        ])
        result=collectors.collect_gitlab("g/p",collectors.ReadOnlyClient("gitlab","x",opener=opener))
        self.assertEqual(result["transport_status"],"partial")
        self.assertTrue(all(not r["evidence_complete"] for r in result["records"]))

    def test_partial_job_collection_propagates_to_collection_state(self):
        opener=FakeOpener([
            ({"workflow_runs":[{"id":4,"head_sha":"deadbeef","conclusion":"failure"}]},{}),
            collectors.urllib.error.HTTPError("https://api.github.com",503,"down",{},None),
        ])
        result=collectors.collect_github("o/r",collectors.ReadOnlyClient("github","x",opener=opener))
        self.assertEqual(result["transport_status"],"partial")
        self.assertEqual(result["records"][0]["transport_status"],"partial")

    def test_redirect_is_not_followed(self):
        opener=FakeOpener([collectors.urllib.error.HTTPError("https://api.github.com",302,"redirect",{"Location":"https://evil.example"},None)])
        result=collectors.collect_github("o/r",collectors.ReadOnlyClient("github","x",opener=opener))
        self.assertEqual(result["transport_status"],"unavailable")
        self.assertEqual(len(opener.urls),1)

    def test_gitlab_test_report_failure_marks_collection_partial(self):
        opener=FakeOpener([
            ([{"id":12,"sha":"cafebabe","ref":"main","status":"failed"}],{}),
            ([{"id":3,"name":"tests","status":"failed"}],{}),
            collectors.urllib.error.HTTPError("https://gitlab.com",404,"missing",{},None),
        ])
        result=collectors.collect_gitlab("g/p",collectors.ReadOnlyClient("gitlab","x",opener=opener))
        self.assertEqual(result["transport_status"],"partial")
        self.assertTrue(all(r["transport_status"]=="partial" for r in result["records"]))

    def test_collector_redacts_test_report_failure_text_before_return(self):
        secret="TOKEN=ghp_" + "abcdefghijklmnopqrstuvwxyz1234567890"
        opener=FakeOpener([
            ([{"id":12,"sha":"cafebabe","ref":"main","status":"failed"}],{}),
            ([{"id":3,"name":"tests","status":"failed"}],{}),
            ({"test_suites":[{"name":"unit","test_cases":[{"name":"bad","status":"failed","failure_message":secret}]}]},{}),
        ])
        result=collectors.collect_gitlab("g/p",collectors.ReadOnlyClient("gitlab","x",opener=opener))
        joined=str(result)
        self.assertNotIn(secret,joined)
        self.assertIn("[REDACTED]",joined)

    def test_response_size_limit_is_enforced(self):
        class LargeResponse(FakeResponse):
            def read(self, size=-1):
                return b"x" * (collectors.MAX_RESPONSE_BYTES + 1)
        class LargeOpener:
            def open(self, request, timeout=0): return LargeResponse({})
        client=collectors.ReadOnlyClient("github","x",opener=LargeOpener())
        with self.assertRaises(collectors.CollectionError):
            client.get_json("https://api.github.com/repos/o/r/actions/runs")

    def test_total_response_byte_budget_is_enforced(self):
        opener=FakeOpener([({"a":1},{}),({"b":2},{})])
        client=collectors.ReadOnlyClient("github","x",max_total_bytes=12,opener=opener)
        client.get_json("https://api.github.com/first")
        with self.assertRaises(collectors.CollectionError):
            client.get_json("https://api.github.com/second")

    def test_token_header_injection_is_rejected(self):
        with self.assertRaises(ValueError):
            collectors.ReadOnlyClient("github","bad\r\nheader",opener=FakeOpener([]))

    def test_cli_reports_invalid_token_header_without_traceback(self):
        stderr = io.StringIO()
        with mock.patch.object(sys, "argv", ["ci_failure_collectors.py", "--provider", "github", "--project", "o/r"]), \
             mock.patch.dict(collectors.os.environ, {"GITHUB_TOKEN": "bad\r\nheader"}), \
             redirect_stderr(stderr):
            result = collectors.main()
        self.assertEqual(result, 2)
        self.assertIn("invalid header characters", stderr.getvalue())
        self.assertNotIn("Traceback", stderr.getvalue())

    def test_request_budget_is_enforced(self):
        client=collectors.ReadOnlyClient("github","x",max_requests=0,opener=FakeOpener([]))
        with self.assertRaises(collectors.CollectionError):
            client.get_json("https://api.github.com/repos/o/r/actions/runs")

    def test_invalid_host_is_rejected_before_request(self):
        client=collectors.ReadOnlyClient("github","x",opener=FakeOpener([]))
        with self.assertRaises(collectors.CollectionError):
            client.get_json("https://evil.example/api")
        self.assertEqual(client.requests,0)

if __name__=="__main__": unittest.main()
