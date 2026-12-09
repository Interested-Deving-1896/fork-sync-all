import sys
import unittest
from pathlib import Path
from urllib.parse import parse_qs, urlparse

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from commit_checks_github_workflow_collector import CollectionError, collect_evidence, collect_pages

SHA = "a" * 40
TOKEN = "fixture-token"


class FakeAPI:
    def __init__(self, responses):
        self.responses = responses
        self.calls = []

    def __call__(self, url, token):
        self.calls.append(url)
        if token != TOKEN:
            raise AssertionError("token was not passed to provider adapter")
        parsed = urlparse(url)
        key = (parsed.path, parse_qs(parsed.query).get("page", ["1"])[0])
        result = self.responses.get(key)
        if isinstance(result, Exception):
            raise result
        if result is None:
            raise AssertionError(f"unexpected request: {url}")
        return result


def policy():
    return {"required_checks": ["build"], "max_age_seconds": 3600}


def envelope_api():
    return "/repos/acme/app/actions/runs", "/repos/acme/app/actions/runs/17/jobs"


class WorkflowCollectorTests(unittest.TestCase):
    def test_collects_run_and_all_job_attempts(self):
        run_path, jobs_path = envelope_api()
        api = FakeAPI({
            (run_path, "1"): ({
                "total_count": 1,
                "workflow_runs": [{
                    "id": 17, "name": "CI", "workflow_id": 5, "head_sha": SHA, "run_number": 8,
                    "run_attempt": 2, "status": "completed", "conclusion": "success",
                    "updated_at": "2026-12-09T10:00:00Z",
                    "html_url": "https://github.com/acme/app/actions/runs/17"
                }]
            }, {}),
            (jobs_path, "1"): ({
                "total_count": 2,
                "jobs": [
                    {"id": 21, "name": "build", "head_sha": SHA, "run_attempt": 1,
                     "status": "completed", "conclusion": "failure",
                     "html_url": "https://github.com/acme/app/actions/runs/17/job/21",
                     "runner_name": "linux-x64"},
                    {"id": 22, "name": "build", "head_sha": SHA, "run_attempt": 2,
                     "status": "completed", "conclusion": "success",
                     "html_url": "https://github.com/acme/app/actions/runs/17/job/22"}
                ]
            }, {})
        })
        evidence = collect_evidence(repository="acme/app", commit_sha=SHA, token=TOKEN,
                                    policy=policy(), api_get=api,
                                    observed_at="2026-12-09T10:00:00Z")
        self.assertTrue(evidence["observation"]["complete"])
        self.assertEqual(len(evidence["checks"]), 3)
        self.assertEqual(evidence["checks"][0]["source"], "github.workflow_run")
        self.assertEqual(evidence["checks"][0]["name"], "workflow:CI#17")
        self.assertEqual(evidence["checks"][0]["workflow_id"], 5)
        self.assertEqual(evidence["checks"][0]["conclusion"], "success")
        self.assertEqual(evidence["checks"][1]["source"], "github.workflow_job")
        self.assertEqual(evidence["checks"][1]["run_id"], 17)
        self.assertEqual(evidence["checks"][1]["attempt"], 1)
        self.assertEqual(evidence["checks"][2]["attempt"], 2)
        self.assertEqual(evidence["checks"][1]["workflow_name"], "CI")
        self.assertEqual(evidence["checks"][1]["runner_name"], "linux-x64")
        self.assertTrue(any("filter=all" in call for call in api.calls))

    def test_normalizes_uppercase_commit_sha(self):
        run_path, _ = envelope_api()
        api = FakeAPI({(run_path, "1"): ({"total_count": 0, "workflow_runs": []}, {})})
        evidence = collect_evidence(repository="acme/app", commit_sha=SHA.upper(), token=TOKEN,
                                    policy=policy(), api_get=api)
        self.assertEqual(evidence["commit_sha"], SHA)
        self.assertTrue(evidence["observation"]["complete"])
        self.assertIn(f"head_sha={SHA}", api.calls[0])

    def test_paginates_workflow_runs_and_all_attempt_jobs(self):
        run_path = "/repos/acme/app/actions/runs"
        jobs17 = "/repos/acme/app/actions/runs/17/jobs"
        jobs18 = "/repos/acme/app/actions/runs/18/jobs"
        run_page2 = f"https://api.github.com{run_path}?head_sha={SHA}&per_page=100&page=2"
        jobs_page2 = f"https://api.github.com{jobs17}?filter=all&per_page=100&page=2"
        api = FakeAPI({
            (run_path, "1"): ({
                "total_count": 2,
                "workflow_runs": [{"id": 17, "name": "CI", "head_sha": SHA}]
            }, {"Link": f'<{run_page2}>; rel="next"'}),
            (run_path, "2"): ({
                "total_count": 2,
                "workflow_runs": [{"id": 18, "name": "Docs", "head_sha": SHA}]
            }, {}),
            (jobs17, "1"): ({
                "total_count": 2,
                "jobs": [{"id": 21, "name": "build", "head_sha": SHA, "run_id": 17,
                          "run_attempt": 1, "status": "completed", "conclusion": "failure"}]
            }, {"Link": f'<{jobs_page2}>; rel="next"'}),
            (jobs17, "2"): ({
                "total_count": 2,
                "jobs": [{"id": 22, "name": "build", "head_sha": SHA, "run_id": 17,
                          "run_attempt": 2, "status": "completed", "conclusion": "success"}]
            }, {}),
            (jobs18, "1"): ({"total_count": 0, "jobs": []}, {})
        })
        evidence = collect_evidence(repository="acme/app", commit_sha=SHA, token=TOKEN,
                                    policy=policy(), api_get=api)
        self.assertTrue(evidence["observation"]["complete"])
        self.assertEqual(len(evidence["checks"]), 4)
        self.assertEqual(evidence["observation"]["sources"][0]["pages"], 2)
        self.assertEqual(evidence["observation"]["sources"][1]["pages"], 2)
        self.assertEqual(evidence["checks"][2]["attempt"], 1)
        self.assertEqual(evidence["checks"][3]["attempt"], 2)

    def test_run_without_jobs_is_not_misreported_as_no_checks(self):
        run_path, jobs_path = envelope_api()
        api = FakeAPI({
            (run_path, "1"): ({"total_count": 1, "workflow_runs": [
                {"id": 17, "name": "CI", "head_sha": SHA, "status": "completed",
                 "conclusion": "success"}
            ]}, {}),
            (jobs_path, "1"): ({"total_count": 0, "jobs": []}, {})
        })
        evidence = collect_evidence(repository="acme/app", commit_sha=SHA, token=TOKEN,
                                    policy=policy(), api_get=api)
        self.assertTrue(evidence["observation"]["complete"])
        self.assertEqual(len(evidence["checks"]), 1)
        self.assertEqual(evidence["checks"][0]["source"], "github.workflow_run")

    def test_empty_complete_run_collection_is_complete(self):
        run_path, _ = envelope_api()
        api = FakeAPI({(run_path, "1"): ({"total_count": 0, "workflow_runs": []}, {})})
        evidence = collect_evidence(repository="acme/app", commit_sha=SHA, token=TOKEN,
                                    policy=policy(), api_get=api)
        self.assertTrue(evidence["observation"]["complete"])
        self.assertEqual(evidence["checks"], [])
        self.assertEqual(evidence["observation"]["sources"][0]["records_count"], 0)

    def test_missing_total_count_fails_closed(self):
        run_path, _ = envelope_api()
        api = FakeAPI({(run_path, "1"): ({"workflow_runs": []}, {})})
        evidence = collect_evidence(repository="acme/app", commit_sha=SHA, token=TOKEN,
                                    policy=policy(), api_get=api)
        self.assertFalse(evidence["observation"]["complete"])
        self.assertIn("total_count", evidence["observation"]["sources"][0]["error"])

    def test_rejects_mismatched_run_sha(self):
        run_path, _ = envelope_api()
        api = FakeAPI({(run_path, "1"): ({
            "total_count": 1, "workflow_runs": [{"id": 17, "head_sha": "b" * 40}]
        }, {})})
        evidence = collect_evidence(repository="acme/app", commit_sha=SHA, token=TOKEN,
                                    policy=policy(), api_get=api)
        self.assertFalse(evidence["observation"]["complete"])
        self.assertEqual(evidence["checks"], [])

    def test_rejects_missing_or_mismatched_job_sha_and_parent_run(self):
        run_path, jobs_path = envelope_api()
        api = FakeAPI({
            (run_path, "1"): ({"total_count": 1, "workflow_runs": [
                {"id": 17, "head_sha": SHA, "run_attempt": 1, "name": "CI"}
            ]}, {}),
            (jobs_path, "1"): ({"total_count": 3, "jobs": [
                {"id": 21, "name": "missing", "status": "completed"},
                {"id": 22, "name": "wrong", "head_sha": "b" * 40, "status": "completed"},
                {"id": 23, "name": "wrong-run", "head_sha": SHA, "run_id": 18, "status": "completed"}
            ]}, {})
        })
        evidence = collect_evidence(repository="acme/app", commit_sha=SHA, token=TOKEN,
                                    policy=policy(), api_get=api)
        self.assertFalse(evidence["observation"]["complete"])
        self.assertEqual([check["source"] for check in evidence["checks"]], ["github.workflow_run"])
        self.assertFalse(evidence["observation"]["sources"][1]["complete"])

    def test_job_pagination_must_be_complete(self):
        _, jobs_path = envelope_api()
        api = FakeAPI({(jobs_path, "1"): ({"total_count": 101, "jobs": []}, {})})
        with self.assertRaisesRegex(CollectionError, "pagination ended"):
            collect_pages(f"{jobs_path}?filter=all", TOKEN, api_get=api)

    def test_rejects_changed_pagination_query_scope(self):
        path = "/repos/acme/app/actions/runs"
        next_url = f"https://api.github.com{path}?head_sha={'b' * 40}&per_page=100&page=2"
        api = FakeAPI({(path, "1"): ({
            "total_count": 101, "workflow_runs": [{"id": 1}],
        }, {"Link": f'<{next_url}>; rel="next"'})})
        with self.assertRaisesRegex(CollectionError, "query parameters"):
            collect_pages(f"{path}?head_sha={SHA}", TOKEN, api_get=api)

    def test_rejects_duplicate_native_ids(self):
        path = "/repos/acme/app/actions/runs"
        api = FakeAPI({(path, "1"): ({
            "total_count": 2, "workflow_runs": [{"id": 17}, {"id": 17}],
        }, {})})
        with self.assertRaisesRegex(CollectionError, "duplicate native IDs"):
            collect_pages(path, TOKEN, api_get=api)

    def test_rejects_invalid_native_ids(self):
        path = "/repos/acme/app/actions/runs"
        api = FakeAPI({(path, "1"): ({
            "total_count": 1, "workflow_runs": [{"id": {"unexpected": "object"}}],
        }, {})})
        with self.assertRaisesRegex(CollectionError, "invalid native ID"):
            collect_pages(path, TOKEN, api_get=api)

    def test_rejects_cross_origin_next_link(self):
        run_path, _ = envelope_api()
        api = FakeAPI({(run_path, "1"): ({
            "total_count": 0, "workflow_runs": []
        }, {"Link": '<https://evil.example/steal?page=2&per_page=100>; rel="next"'})})
        with self.assertRaisesRegex(CollectionError, "unsafe"):
            collect_pages(run_path, TOKEN, api_get=api)

    def test_requires_full_sha_and_explicit_policy(self):
        with self.assertRaisesRegex(CollectionError, "full"):
            collect_evidence(repository="acme/app", commit_sha="abc", token=TOKEN, policy=policy())
        with self.assertRaisesRegex(CollectionError, "required_checks"):
            collect_evidence(repository="acme/app", commit_sha=SHA, token=TOKEN,
                             policy={"max_age_seconds": 60})


if __name__ == "__main__":
    unittest.main()
