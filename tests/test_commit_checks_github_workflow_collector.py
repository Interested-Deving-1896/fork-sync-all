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
    run_path = f"/repos/acme/app/actions/runs"
    jobs_path = f"/repos/acme/app/actions/runs/17/jobs"
    return run_path, jobs_path


class WorkflowCollectorTests(unittest.TestCase):
    def test_collects_runs_and_all_attempt_jobs(self):
        run_path, jobs_path = envelope_api()
        api = FakeAPI({
            (run_path, "1"): ({
                "total_count": 1,
                "workflow_runs": [{
                    "id": 17, "name": "CI", "head_sha": SHA, "run_number": 8,
                    "run_attempt": 2, "html_url": "https://github.com/acme/app/actions/runs/17"
                }]
            }, {}),
            (jobs_path, "1"): ({
                "total_count": 2,
                "jobs": [
                    {"id": 21, "name": "build", "head_sha": SHA, "status": "completed",
                     "conclusion": "failure", "html_url": "https://github.com/acme/app/actions/runs/17/job/21",
                     "runner_name": "linux-x64"},
                    {"id": 22, "name": "build", "head_sha": SHA, "status": "completed",
                     "conclusion": "success", "html_url": "https://github.com/acme/app/actions/runs/17/job/22"}
                ]
            }, {})
        })
        evidence = collect_evidence(repository="acme/app", commit_sha=SHA, token=TOKEN,
                                    policy=policy(), api_get=api,
                                    observed_at="2026-12-09T10:00:00Z")
        self.assertTrue(evidence["observation"]["complete"])
        self.assertEqual(len(evidence["checks"]), 2)
        self.assertEqual(evidence["checks"][0]["source"], "github.workflow_job")
        self.assertEqual(evidence["checks"][0]["run_id"], 17)
        self.assertEqual(evidence["checks"][0]["attempt"], 2)
        self.assertEqual(evidence["checks"][0]["workflow_name"], "CI")
        self.assertEqual(evidence["checks"][0]["runner_name"], "linux-x64")
        self.assertTrue(all("filter=all" in call for call in api.calls if call.endswith("/jobs?filter=all&per_page=100&page=1")))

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

    def test_rejects_missing_or_mismatched_job_sha(self):
        run_path, jobs_path = envelope_api()
        api = FakeAPI({
            (run_path, "1"): ({"total_count": 1, "workflow_runs": [
                {"id": 17, "head_sha": SHA, "run_attempt": 1}
            ]}, {}),
            (jobs_path, "1"): ({"total_count": 2, "jobs": [
                {"id": 21, "name": "missing", "status": "completed"},
                {"id": 22, "name": "wrong", "head_sha": "b" * 40, "status": "completed"}
            ]}, {})
        })
        evidence = collect_evidence(repository="acme/app", commit_sha=SHA, token=TOKEN,
                                    policy=policy(), api_get=api)
        self.assertFalse(evidence["observation"]["complete"])
        self.assertEqual(evidence["checks"], [])
        self.assertFalse(evidence["observation"]["sources"][1]["complete"])

    def test_job_pagination_must_be_complete(self):
        _, jobs_path = envelope_api()
        url = f"https://api.github.com{jobs_path}?filter=all&per_page=100&page=1"
        api = FakeAPI({(jobs_path, "1"): ({
            "total_count": 101, "jobs": []
        }, {})})
        with self.assertRaisesRegex(CollectionError, "pagination ended"):
            collect_pages(f"{jobs_path}?filter=all", TOKEN, api_get=api)

    def test_rejects_cross_origin_next_link(self):
        run_path, _ = envelope_api()
        url = f"https://api.github.com{run_path}?per_page=100&page=1"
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
