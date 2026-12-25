import sys
import unittest
from pathlib import Path
from urllib.parse import urlparse, parse_qs

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from commit_checks_gitlab_collector import CollectionError, collect_evidence, collect_pages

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
        key = (urlparse(url).path, parse_qs(urlparse(url).query).get("page", ["1"])[0])
        result = self.responses.get(key)
        if isinstance(result, Exception):
            raise result
        if result is None:
            raise AssertionError(f"unexpected request: {url}")
        return result


def policy():
    return {"required_checks": ["build"], "max_age_seconds": 3600}


class GitLabCollectorTests(unittest.TestCase):
    def test_collects_statuses_pipelines_and_retried_jobs(self):
        base = "/api/v4/projects/acme%2Fapp"
        api = FakeAPI({
            (base + f"/repository/commits/{SHA}/statuses", "1"): (
                [{"id": 4, "name": "legacy", "sha": SHA, "status": "success",
                  "pipeline_id": 8, "created_at": "2026-12-08T10:00:00Z"}], {}),
            (base + "/pipelines", "1"): (
                [{"id": 8, "sha": SHA, "status": "success"}], {}),
            (base + "/pipelines/8/jobs", "1"): (
                [{"id": 9, "name": "build", "status": "failed", "commit": {"id": SHA},
                  "pipeline": {"id": 8}, "retried": True, "web_url": "https://gitlab.com/acme/app/-/jobs/9"},
                 {"id": 10, "name": "build", "status": "success", "commit": {"id": SHA},
                  "pipeline": {"id": 8}, "web_url": "https://gitlab.com/acme/app/-/jobs/10"}], {}),
        })
        evidence = collect_evidence(project="acme/app", commit_sha=SHA, token=TOKEN,
                                    policy=policy(), api_get=api,
                                    observed_at="2026-12-08T12:00:00Z")
        self.assertTrue(evidence["observation"]["complete"])
        self.assertEqual(evidence["repository"]["provider"], "gitlab")
        self.assertEqual([c["source"] for c in evidence["checks"]],
                         ["gitlab.commit_status", "gitlab.pipeline_job", "gitlab.pipeline_job"])
        self.assertEqual(evidence["checks"][1]["conclusion"], "failed")
        self.assertTrue(evidence["checks"][1]["retried"])
        self.assertNotIn("attempt", evidence["checks"][1])
        self.assertEqual(len(api.calls), 3)

    def test_paginates_using_gitlab_next_page_header(self):
        path = f"/projects/acme%2Fapp/repository/commits/{SHA}/statuses"
        api_path = "/api/v4" + path
        first = [{"id": 1, "name": "one", "sha": SHA, "status": "success"}]
        second = [{"id": 2, "name": "two", "sha": SHA, "status": "success"}]
        api = FakeAPI({
            (api_path, "1"): (first, {"X-Next-Page": "2"}),
            (api_path, "2"): (second, {"X-Next-Page": ""}),
        })
        records, pages = collect_pages(path + "?all=true", TOKEN, api_get=api)
        self.assertEqual(len(records), 2)
        self.assertEqual(pages, 2)
        self.assertEqual(parse_qs(urlparse(api.calls[0]).query)["all"], ["true"])

    def test_rejects_cross_origin_pagination(self):
        path = f"/projects/acme%2Fapp/repository/commits/{SHA}/statuses"
        api = FakeAPI({("/api/v4" + path, "1"): ([], {"Link": '<https://evil.example/steal?page=2&per_page=100>; rel="next"'})})
        with self.assertRaisesRegex(CollectionError, "unsafe"):
            collect_pages(path, TOKEN, api_get=api)

    def test_api_failure_marks_source_incomplete(self):
        class FailingAPI:
            def __call__(self, url, token):
                if urlparse(url).path.endswith("/statuses"):
                    raise CollectionError("GitLab API returned HTTP 403")
                return [], {}
        evidence = collect_evidence(project="acme/app", commit_sha=SHA, token=TOKEN,
                                    policy=policy(), api_get=FailingAPI())
        self.assertFalse(evidence["observation"]["complete"])
        self.assertIn("HTTP 403", evidence["observation"]["sources"][0]["error"])

    def test_rejects_pipeline_for_different_sha(self):
        base = "/api/v4/projects/acme%2Fapp"
        api = FakeAPI({
            (base + f"/repository/commits/{SHA}/statuses", "1"): ([], {}),
            (base + "/pipelines", "1"): ([{"id": 8, "sha": "b" * 40}], {}),
        })
        evidence = collect_evidence(project="acme/app", commit_sha=SHA, token=TOKEN,
                                    policy=policy(), api_get=api)
        self.assertFalse(evidence["observation"]["complete"])
        self.assertIn("different commit SHA", evidence["observation"]["sources"][1]["error"])

    def test_rejects_missing_status_and_job_commit_sha(self):
        base = "/api/v4/projects/acme%2Fapp"
        api = FakeAPI({
            (base + f"/repository/commits/{SHA}/statuses", "1"): (
                [{"id": 4, "name": "missing-sha", "status": "success"}], {}),
            (base + "/pipelines", "1"): (
                [{"id": 8, "sha": SHA, "status": "success"}], {}),
            (base + "/pipelines/8/jobs", "1"): (
                [{"id": 9, "name": "missing-job-sha", "status": "success",
                  "pipeline": {"id": 8}}], {}),
        })
        evidence = collect_evidence(project="acme/app", commit_sha=SHA, token=TOKEN,
                                    policy=policy(), api_get=api)
        self.assertFalse(evidence["observation"]["complete"])
        self.assertFalse(evidence["observation"]["sources"][0]["complete"])
        self.assertFalse(evidence["observation"]["sources"][2]["complete"])
        self.assertEqual(evidence["checks"], [])

    def test_requires_explicit_policy_and_full_sha(self):
        with self.assertRaisesRegex(CollectionError, "full"):
            collect_evidence(project="acme/app", commit_sha="abc", token=TOKEN, policy=policy())
        with self.assertRaisesRegex(CollectionError, "required_checks"):
            collect_evidence(project="acme/app", commit_sha=SHA, token=TOKEN,
                             policy={"max_age_seconds": 60})


if __name__ == "__main__":
    unittest.main()
