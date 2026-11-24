import unittest
from unittest.mock import patch
from scripts.observe_commit_lifecycle import observe

SHA = "c" * 40


class ObservationOrchestrationTests(unittest.TestCase):
    def test_github_collector_and_aggregator_are_wired(self):
        observation = {
            "schema_version": "1.0", "provider": "github", "repository": "owner/repo",
            "commit_sha": SHA, "observed_at": "2026-11-24T00:00:00Z",
            "collection_complete": True,
            "check_runs": [{"name": "tests", "status": "completed", "conclusion": "success"}],
            "commit_statuses": [], "errors": [],
        }
        with patch("scripts.observe_commit_lifecycle.collect_github", return_value=observation) as collector:
            result = observe("github", "owner/repo", SHA, token="secret")
        collector.assert_called_once_with("owner/repo", SHA, token="secret", api_root="https://api.github.com")
        self.assertTrue(result["result"]["is_verified_success"])

    def test_gitlab_collector_and_aggregator_are_wired(self):
        observation = {
            "schema_version": "1.0", "provider": "gitlab", "repository": "group/subgroup/project",
            "commit_sha": SHA, "observed_at": "2026-11-24T00:00:00Z",
            "collection_complete": True, "check_runs": [],
            "commit_statuses": [{"context": "pipeline", "state": "success"}], "errors": [],
        }
        with patch("scripts.observe_commit_lifecycle.collect_gitlab", return_value=observation) as collector:
            result = observe("gitlab", "group/subgroup/project", SHA, token="secret",
                             api_root="https://gitlab.example/api/v4")
        collector.assert_called_once_with("group/subgroup/project", SHA, token="secret",
                                          api_root="https://gitlab.example/api/v4")
        self.assertTrue(result["result"]["is_verified_success"])

    def test_incomplete_provider_collection_never_becomes_green(self):
        observation = {
            "schema_version": "1.0", "provider": "github", "repository": "owner/repo",
            "commit_sha": SHA, "observed_at": "2026-11-24T00:00:00Z",
            "collection_complete": False,
            "check_runs": [{"name": "tests", "status": "completed", "conclusion": "success"}],
            "commit_statuses": [], "errors": ["HTTP 403"],
        }
        with patch("scripts.observe_commit_lifecycle.collect_github", return_value=observation):
            result = observe("github", "owner/repo", SHA)
        self.assertEqual(result["result"]["classification"], "incomplete")
        self.assertFalse(result["result"]["is_verified_success"])

    def test_sha_mismatch_never_becomes_green(self):
        observation = {
            "schema_version": "1.0", "provider": "github", "repository": "owner/repo",
            "commit_sha": "d" * 40, "observed_at": "2026-11-24T00:00:00Z",
            "collection_complete": True,
            "check_runs": [{"name": "tests", "status": "completed", "conclusion": "success"}],
            "commit_statuses": [], "errors": [],
        }
        with patch("scripts.observe_commit_lifecycle.collect_github", return_value=observation):
            result = observe("github", "owner/repo", SHA)
        self.assertEqual(result["result"]["classification"], "incomplete")
        self.assertFalse(result["result"]["is_verified_success"])


if __name__ == "__main__":
    unittest.main()
