import json
import unittest
from scripts.collect_github_commit_evidence import CollectionError, collect

SHA = "b" * 40
REPO = "owner/repo"


class Response:
    def __init__(self, payload, link=None):
        self.raw = json.dumps(payload).encode()
        self.headers = {"Link": link} if link else {}

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def read(self):
        return self.raw


class FakeOpener:
    def __init__(self, responses):
        self.responses = responses
        self.calls = []

    def __call__(self, request, timeout=30):
        self.calls.append(request.full_url)
        if request.full_url not in self.responses:
            raise AssertionError("unexpected URL: " + request.full_url)
        value = self.responses[request.full_url]
        if isinstance(value, Exception):
            raise value
        return value


class GitHubCollectorTests(unittest.TestCase):
    def setUp(self):
        self.base = f"https://api.github.com/repos/{REPO}/commits/{SHA}"

    def test_collects_both_endpoints(self):
        opener = FakeOpener({
            self.base + "/check-runs?per_page=100": Response({
                "total_count": 1,
                "check_runs": [{"name": "tests", "status": "completed", "conclusion": "success"}],
            }),
            self.base + "/statuses?per_page=100": Response([
                {"context": "ci", "state": "success", "updated_at": "2026-11-24T00:00:00Z", "target_url": "https://example.test"}
            ]),
        })
        result = collect(REPO, SHA, opener=opener)
        self.assertTrue(result["collection_complete"])
        self.assertEqual(len(result["check_runs"]), 1)
        self.assertEqual(result["commit_statuses"][0]["context"], "ci")

    def test_paginates_check_runs_and_statuses(self):
        checks_page = f"https://api.github.com/repos/owner/repo/commits/{SHA}/check-runs?page=2"
        statuses_page = f"https://api.github.com/repos/owner/repo/commits/{SHA}/statuses?page=2"
        opener = FakeOpener({
            self.base + "/check-runs?per_page=100": Response({
                "total_count": 2,
                "check_runs": [{"name": "one", "status": "completed", "conclusion": "success"}],
            }, f'<{checks_page}>; rel="next"'),
            checks_page: Response({"total_count": 2, "check_runs": [
                {"name": "two", "status": "completed", "conclusion": "success"}
            ]}),
            self.base + "/statuses?per_page=100": Response([
                {"context": "ci", "state": "pending", "updated_at": "2026-11-23T00:00:00Z"}
            ], f'<{statuses_page}>; rel="next"'),
            statuses_page: Response([
                {"context": "ci", "state": "success", "updated_at": "2026-11-24T00:00:00Z"}
            ]),
        })
        result = collect(REPO, SHA, opener=opener)
        self.assertTrue(result["collection_complete"])
        self.assertEqual(len(result["check_runs"]), 2)
        self.assertEqual(result["commit_statuses"][0]["state"], "success")
        self.assertEqual(len(opener.calls), 4)

    def test_supports_github_enterprise_api_root(self):
        root = "https://github.example.test/api/v3"
        base = f"{root}/repos/{REPO}/commits/{SHA}"
        opener = FakeOpener({
            base + "/check-runs?per_page=100": Response({
                "total_count": 1,
                "check_runs": [{"name": "tests", "status": "completed", "conclusion": "success"}],
            }),
            base + "/statuses?per_page=100": Response([]),
        })
        result = collect(REPO, SHA, opener=opener, api_root=root)
        self.assertTrue(result["collection_complete"])
        self.assertEqual(result["provider"], "github")
        self.assertEqual(len(result["check_runs"]), 1)

    def test_pagination_link_outside_host_fails_closed(self):
        opener = FakeOpener({
            self.base + "/check-runs?per_page=100": Response({
                "total_count": 1, "check_runs": []
            }, '<https://attacker.example/steal>; rel="next"'),
            self.base + "/statuses?per_page=100": Response([]),
        })
        result = collect(REPO, SHA, opener=opener)
        self.assertFalse(result["collection_complete"])
        self.assertTrue(any("trusted GitHub API origin" in e for e in result["errors"]))

    def test_pagination_link_to_other_endpoint_in_same_repo_fails_closed(self):
        unsafe = f"https://api.github.com/repos/{REPO}/actions/secrets"
        opener = FakeOpener({
            self.base + "/check-runs?per_page=100": Response({
                "total_count": 1, "check_runs": []
            }, f'<{unsafe}>; rel="next"'),
            self.base + "/statuses?per_page=100": Response([]),
        })
        result = collect(REPO, SHA, opener=opener)
        self.assertFalse(result["collection_complete"])
        self.assertTrue(any("commit evidence endpoints" in e for e in result["errors"]))

    def test_pagination_link_with_userinfo_fails_closed(self):
        unsafe = f"https://attacker@api.github.com/repos/{REPO}/commits/{SHA}/check-runs?page=2"
        opener = FakeOpener({
            self.base + "/check-runs?per_page=100": Response({
                "total_count": 1, "check_runs": []
            }, f'<{unsafe}>; rel="next"'),
            self.base + "/statuses?per_page=100": Response([]),
        })
        result = collect(REPO, SHA, opener=opener)
        self.assertFalse(result["collection_complete"])
        self.assertTrue(any("trusted GitHub API origin" in e for e in result["errors"]))

    def test_inconsistent_total_count_fails_closed(self):
        opener = FakeOpener({
            self.base + "/check-runs?per_page=100": Response({"total_count": 4, "check_runs": []}),
            self.base + "/statuses?per_page=100": Response([]),
        })
        result = collect(REPO, SHA, opener=opener)
        self.assertFalse(result["collection_complete"])
        self.assertTrue(any("total_count" in e for e in result["errors"]))

    def test_latest_status_selected_by_timestamp(self):
        opener = FakeOpener({
            self.base + "/check-runs?per_page=100": Response({"total_count": 0, "check_runs": []}),
            self.base + "/statuses?per_page=100": Response([
                {"context": "ci", "state": "success", "updated_at": "2026-11-24T00:00:00Z"},
                {"context": "ci", "state": "pending", "updated_at": "2026-11-23T00:00:00Z"},
            ]),
        })
        result = collect(REPO, SHA, opener=opener)
        self.assertTrue(result["collection_complete"])
        self.assertEqual(result["commit_statuses"][0]["state"], "success")

    def test_same_timestamp_conflict_fails_closed(self):
        opener = FakeOpener({
            self.base + "/check-runs?per_page=100": Response({"total_count": 0, "check_runs": []}),
            self.base + "/statuses?per_page=100": Response([
                {"context": "ci", "state": "success", "updated_at": "2026-11-24T00:00:00Z"},
                {"context": "ci", "state": "failure", "updated_at": "2026-11-24T00:00:00Z"},
            ]),
        })
        result = collect(REPO, SHA, opener=opener)
        self.assertFalse(result["collection_complete"])
        self.assertTrue(any("conflicting states" in e for e in result["errors"]))

    def test_invalid_identity_rejected_before_network(self):
        with self.assertRaises(ValueError):
            collect("owner/repo", "bad-sha", opener=FakeOpener({}))

    def test_malformed_response_fails_closed(self):
        class BadResponse(Response):
            def __init__(self):
                self.raw = b"{not-json"
                self.headers = {}
        opener = FakeOpener({
            self.base + "/check-runs?per_page=100": BadResponse(),
            self.base + "/statuses?per_page=100": Response([]),
        })
        result = collect(REPO, SHA, opener=opener)
        self.assertFalse(result["collection_complete"])
        self.assertTrue(any("malformed JSON" in e for e in result["errors"]))


if __name__ == "__main__":
    unittest.main()
