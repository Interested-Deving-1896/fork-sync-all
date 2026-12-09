import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from commit_checks_github_collector import CollectionError, collect_evidence, collect_pages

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
        page = url.rsplit("page=", 1)[1]
        value = self.responses.get((urlparse_path(url), page))
        if isinstance(value, Exception):
            raise value
        if value is None:
            raise AssertionError(f"unexpected request: {url}")
        return value


def urlparse_path(url):
    from urllib.parse import urlparse
    return urlparse(url).path


def check_page(items, total, link=""):
    return {"check_runs": items, "total_count": total}, {"Link": link}


def status_page(items, link=""):
    return items, {"Link": link}


def policy():
    return {"required_checks": ["build"], "max_age_seconds": 3600}


class CollectorTests(unittest.TestCase):
    def test_paginates_check_runs_and_statuses(self):
        check_url1 = f"https://api.github.com/repos/acme/app/commits/{SHA}/check-runs?per_page=100&page=1"
        check_url2 = f"https://api.github.com/repos/acme/app/commits/{SHA}/check-runs?per_page=100&page=2"
        status_url = f"https://api.github.com/repos/acme/app/commits/{SHA}/statuses?per_page=100&page=1"
        api = FakeAPI({
            (urlparse_path(check_url1), "1"): check_page([{"id": 1, "name": "build", "head_sha": SHA, "status": "completed", "conclusion": "success", "html_url": "https://github.com/acme/app/actions/runs/1"}], 2, f'<{check_url2}>; rel="next"'),
            (urlparse_path(check_url2), "2"): check_page([{"id": 2, "name": "lint", "head_sha": SHA, "status": "completed", "conclusion": "success"}], 2),
            (urlparse_path(status_url), "1"): status_page([{"id": 3, "context": "legacy", "sha": SHA, "state": "success"}]),
        })
        evidence = collect_evidence(repository="acme/app", commit_sha=SHA, token=TOKEN, policy=policy(), api_get=api, observed_at="2026-12-08T12:00:00Z")
        self.assertTrue(evidence["observation"]["complete"])
        self.assertEqual(len(evidence["checks"]), 3)
        self.assertEqual(evidence["observation"]["sources"][0]["pages"], 2)
        self.assertEqual(evidence["checks"][2]["source"], "github.commit_status")
        self.assertEqual(len(api.calls), 3)

    def test_incomplete_total_count_fails_closed(self):
        url = f"https://api.github.com/repos/acme/app/commits/{SHA}/check-runs?per_page=100&page=1"
        api = FakeAPI({(urlparse_path(url), "1"): check_page([], 101)})
        with self.assertRaisesRegex(CollectionError, "total_count"):
            collect_pages(f"/repos/acme/app/commits/{SHA}/check-runs", TOKEN, api_get=api)

    def test_missing_total_count_fails_closed(self):
        url = f"https://api.github.com/repos/acme/app/commits/{SHA}/check-runs?per_page=100&page=1"
        api = FakeAPI({(urlparse_path(url), "1"): ({"check_runs": []}, {})})
        with self.assertRaisesRegex(CollectionError, "total_count"):
            collect_pages(f"/repos/acme/app/commits/{SHA}/check-runs", TOKEN, api_get=api)

    def test_rejects_cross_origin_next_link(self):
        url = f"https://api.github.com/repos/acme/app/commits/{SHA}/check-runs?per_page=100&page=1"
        api = FakeAPI({(urlparse_path(url), "1"): check_page([], 0, '<https://evil.example/steal?page=2>; rel="next"')})
        with self.assertRaisesRegex(CollectionError, "unsafe"):
            collect_pages(f"/repos/acme/app/commits/{SHA}/check-runs", TOKEN, api_get=api)

    def test_api_failure_marks_observation_incomplete(self):
        class FailingAPI:
            def __call__(self, url, token):
                if urlparse_path(url).endswith("/check-runs"):
                    raise CollectionError("GitHub API returned HTTP 403")
                return status_page([])
        evidence = collect_evidence(repository="acme/app", commit_sha=SHA, token=TOKEN, policy=policy(), api_get=FailingAPI(), observed_at="2026-12-08T12:00:00Z")
        self.assertFalse(evidence["observation"]["complete"])
        self.assertEqual(evidence["observation"]["sources"][0]["source"], "github.check_runs")
        self.assertIn("HTTP 403", evidence["observation"]["sources"][0]["error"])
        self.assertEqual(len(evidence["checks"]), 0)

    def test_rejects_missing_or_mismatched_evidence_sha(self):
        check_url = f"https://api.github.com/repos/acme/app/commits/{SHA}/check-runs?per_page=100&page=1"
        status_url = f"https://api.github.com/repos/acme/app/commits/{SHA}/statuses?per_page=100&page=1"
        api = FakeAPI({
            (urlparse_path(check_url), "1"): check_page([
                {"id": 1, "name": "wrong-sha", "head_sha": "b" * 40, "status": "completed", "conclusion": "success"}
            ], 1),
            (urlparse_path(status_url), "1"): status_page([
                {"id": 2, "context": "missing-sha", "state": "success"}
            ]),
        })
        evidence = collect_evidence(repository="acme/app", commit_sha=SHA, token=TOKEN,
                                    policy=policy(), api_get=api)
        self.assertFalse(evidence["observation"]["complete"])
        self.assertEqual(evidence["observation"]["sources"][0]["complete"], False)
        self.assertEqual(evidence["observation"]["sources"][1]["complete"], False)
        self.assertEqual(evidence["checks"], [])

    def test_rejects_short_sha(self):
        with self.assertRaisesRegex(CollectionError, "full"):
            collect_evidence(repository="acme/app", commit_sha="abc", token=TOKEN, policy=policy())

    def test_requires_explicit_policy(self):
        with self.assertRaisesRegex(CollectionError, "required_checks"):
            collect_evidence(repository="acme/app", commit_sha=SHA, token=TOKEN, policy={"max_age_seconds": 60})

    def test_preserves_native_check_run_fields(self):
        item = {"id": 42, "name": "build", "head_sha": SHA, "status": "completed", "conclusion": "failure",
                "check_suite": {"id": 7}, "app": {"slug": "github-actions"}, "html_url": "https://example.test/run",
                "started_at": "2026-12-08T10:00:00Z", "completed_at": "2026-12-08T10:01:00Z"}
        from commit_checks_github_collector import _check_run
        normalized = _check_run(item)
        self.assertEqual(normalized["source"], "github.check_run")
        self.assertEqual(normalized["check_suite_id"], 7)
        self.assertEqual(normalized["conclusion"], "failure")
        self.assertEqual(normalized["target_url"], item["html_url"])


if __name__ == "__main__":
    unittest.main()
