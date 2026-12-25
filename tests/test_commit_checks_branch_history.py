import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from commit_checks_branch_history import CollectionError, collect_recent_branch_history

SHA = "a" * 40
TOKEN = "fixture-token"


class HistoryAPI:
    def __init__(self):
        self.calls = []

    def __call__(self, url, token):
        self.calls.append(url)
        if token != TOKEN:
            raise AssertionError("token not forwarded")
        if "/commits?sha=" in url:
            return [{
                "sha": SHA,
                "html_url": "https://github.com/acme/app/commit/" + SHA,
                "commit": {"message": "subject\nbody", "committer": {"date": "2026-12-08T10:00:00Z"}},
            }], {}
        if url.endswith("/check-runs?per_page=100&page=1"):
            return {"total_count": 1, "check_runs": [{
                "id": 1, "name": "build", "head_sha": SHA, "status": "completed",
                "conclusion": "success", "created_at": "2026-12-08T10:00:00Z",
            }]}, {}
        if url.endswith("/statuses?per_page=100&page=1"):
            return [], {}
        raise AssertionError("unexpected URL " + url)


class BranchHistoryTests(unittest.TestCase):
    def test_collects_recent_commits_and_exact_sha_evidence(self):
        api = HistoryAPI()
        result = collect_recent_branch_history(
            repository="acme/app", branch="main", token=TOKEN,
            policy={"required_checks": ["build"], "max_age_seconds": 3600},
            max_commits=10, api_get=api, observed_at="2026-12-08T10:01:00Z",
        )
        self.assertTrue(result["observation"]["complete"])
        self.assertEqual(result["scope"], {"kind": "latest_commits", "limit": 10, "returned": 1})
        self.assertEqual(result["commits"][0]["commit_sha"], SHA)
        self.assertEqual(result["commits"][0]["evidence"]["commit_sha"], SHA)
        self.assertEqual(result["commits"][0]["message_subject"], "subject")
        self.assertEqual(len(api.calls), 3)

    def test_rejects_invalid_branch_ref(self):
        with self.assertRaisesRegex(CollectionError, "branch"):
            collect_recent_branch_history(
                repository="acme/app", branch="../main", token=TOKEN,
                policy={"required_checks": ["build"], "max_age_seconds": 3600},
                api_get=HistoryAPI(),
            )

    def test_rejects_unbounded_window(self):
        with self.assertRaisesRegex(CollectionError, "between 1 and 100"):
            collect_recent_branch_history(
                repository="acme/app", branch="main", token=TOKEN,
                policy={"required_checks": ["build"], "max_age_seconds": 3600},
                max_commits=101, api_get=HistoryAPI(),
            )


if __name__ == "__main__":
    unittest.main()
