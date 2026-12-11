import importlib.util
import json
import unittest
from pathlib import Path
from unittest.mock import patch

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "automation-github-run-evidence.py"
SPEC = importlib.util.spec_from_file_location("automation_github_run_evidence", SCRIPT)
MODULE = importlib.util.module_from_spec(SPEC)
assert SPEC and SPEC.loader
SPEC.loader.exec_module(MODULE)


class GitHubRunEvidenceTests(unittest.TestCase):
    @patch.object(MODULE.PROVIDER, "project_coordinates", return_value=["sample/repo"])
    @patch.object(MODULE.PROVIDER, "verify_namespace")
    @patch.object(MODULE.PROVIDER, "get_json")
    def test_collects_run_and_artifact_metadata_only(self, get_json, _verify, _projects):
        get_json.side_effect = [
            {"workflow_runs": [{
                "id": 10, "workflow_id": 2, "run_number": 7, "run_attempt": 1,
                "name": "CI", "path": ".github/workflows/ci.yml", "event": "push",
                "status": "completed", "conclusion": "success", "head_branch": "main",
                "head_sha": "a" * 40, "created_at": "2026-12-01T00:00:00Z",
                "updated_at": "2026-12-01T00:01:00Z", "run_started_at": "2026-12-01T00:00:10Z",
                "html_url": "https://github.com/sample/repo/actions/runs/10",
                "actor": {"login": "must-not-be-exported"},
            }]},
            {"jobs": [{
                "id": 30, "name": "test", "status": "completed", "conclusion": "success",
                "started_at": "2026-12-01T00:00:20Z", "completed_at": "2026-12-01T00:00:50Z",
                "steps": [{"number": 1, "name": "Sensitive-looking dynamic value", "status": "completed", "conclusion": "success"}],
                "runner_name": "must-not-be-exported",
            }]},
            {"artifacts": [{
                "id": 20, "name": "test-results", "size_in_bytes": 1024,
                "expired": False, "created_at": "2026-12-01T00:01:00Z",
                "expires_at": "2026-12-31T00:01:00Z", "digest": "sha256:" + "b" * 64,
                "archive_download_url": "https://example.invalid/private",
            }]},
        ]
        result = MODULE.inventory("sample")
        run = result["repositories"][0]["runs"][0]
        self.assertEqual(run["id"], 10)
        self.assertEqual(run["conclusion"], "success")
        self.assertEqual(run["artifacts"][0]["id"], 20)
        self.assertEqual(run["jobs"][0]["id"], 30)
        self.assertEqual(run["jobs"][0]["steps"][0]["conclusion"], "success")
        self.assertNotIn("Sensitive-looking dynamic value", json.dumps(run))
        self.assertNotIn("must-not-be-exported", json.dumps(result))
        self.assertTrue(run["job_coverage"]["complete"])
        self.assertFalse(result["safety"]["artifact_archives_downloaded"])
        self.assertFalse(result["safety"]["provider_writes"])
        self.assertNotIn("must-not-be-exported", json.dumps(result))
        self.assertNotIn("archive_download_url", json.dumps(result))
        self.assertEqual(result["coverage"], "complete-for-visible-repositories")

    @patch.object(MODULE.PROVIDER, "project_coordinates", return_value=["sample/repo"])
    @patch.object(MODULE.PROVIDER, "verify_namespace")
    @patch.object(MODULE.PROVIDER, "get_json", side_effect=MODULE.PROVIDER.ProviderError("denied"))
    def test_inaccessible_runs_make_coverage_partial(self, _get, _verify, _projects):
        result = MODULE.inventory("sample")
        self.assertEqual(result["coverage"], "partial")
        self.assertEqual(result["failures"][0]["status"], "inaccessible-or-unverified")

    @patch.object(MODULE.PROVIDER, "project_coordinates", return_value=["sample/repo"])
    @patch.object(MODULE.PROVIDER, "verify_namespace")
    @patch.object(MODULE.PROVIDER, "get_json")
    def test_artifact_api_failure_is_explicit(self, get_json, _verify, _projects):
        get_json.side_effect = [
            {"workflow_runs": [{"id": 10, "head_sha": "a" * 40}]},
            {"jobs": []},
            MODULE.PROVIDER.ProviderError("artifact metadata denied"),
        ]
        result = MODULE.inventory("sample")
        run = result["repositories"][0]["runs"][0]
        self.assertFalse(run["artifact_coverage"]["complete"])
        self.assertIn("denied", run["artifact_coverage"]["error"])
        self.assertEqual(result["coverage"], "partial")

    @patch.object(MODULE.PROVIDER, "project_coordinates", return_value=["sample/repo"])
    @patch.object(MODULE.PROVIDER, "verify_namespace")
    @patch.object(MODULE.PROVIDER, "get_json")
    def test_job_api_failure_is_explicit(self, get_json, _verify, _projects):
        get_json.side_effect = [
            {"workflow_runs": [{"id": 10}]},
            MODULE.PROVIDER.ProviderError("job metadata denied"),
            {"artifacts": []},
        ]
        result = MODULE.inventory("sample")
        run = result["repositories"][0]["runs"][0]
        self.assertFalse(run["job_coverage"]["complete"])
        self.assertIn("denied", run["job_coverage"]["error"])
        self.assertEqual(result["coverage"], "partial")

    @patch.object(MODULE.PROVIDER, "project_coordinates", return_value=["sample/repo"])
    @patch.object(MODULE.PROVIDER, "verify_namespace")
    @patch.object(MODULE.PROVIDER, "get_json")
    def test_job_limit_is_reported_as_partial(self, get_json, _verify, _projects):
        get_json.side_effect = [
            {"workflow_runs": [{"id": 10}]},
            {"jobs": [{"id": 1}, {"id": 2}]},
            {"artifacts": []},
        ]
        result = MODULE.inventory("sample", max_jobs_per_run=1)
        run = result["repositories"][0]["runs"][0]
        self.assertEqual(len(run["jobs"]), 1)
        self.assertTrue(run["job_coverage"]["limit_reached"])
        self.assertEqual(result["coverage"], "partial")

    @patch.object(MODULE.PROVIDER, "project_coordinates", return_value=["sample/repo"])
    @patch.object(MODULE.PROVIDER, "verify_namespace")
    @patch.object(MODULE.PROVIDER, "get_json")
    def test_run_limit_is_reported_as_partial(self, get_json, _verify, _projects):
        get_json.return_value = {"workflow_runs": [{"id": i} for i in range(3)]}
        result = MODULE.inventory("sample", max_runs_per_project=2)
        self.assertEqual(len(result["repositories"][0]["runs"]), 2)
        self.assertTrue(result["repositories"][0]["coverage"]["run_limit_reached"])
        self.assertEqual(result["coverage"], "partial")

    @patch.object(MODULE.PROVIDER, "project_coordinates", return_value=["sample/repo"])
    @patch.object(MODULE.PROVIDER, "verify_namespace")
    @patch.object(MODULE.PROVIDER, "get_json")
    def test_malformed_artifact_collection_is_partial(self, get_json, _verify, _projects):
        get_json.side_effect = [
            {"workflow_runs": [{"id": 10}]},
            {"jobs": []},
            {"artifacts": [{"id": 1}, "unexpected-entry"]},
        ]
        result = MODULE.inventory("sample")
        run = result["repositories"][0]["runs"][0]
        self.assertFalse(run["artifact_coverage"]["complete"])
        self.assertIn("malformed", run["artifact_coverage"]["error"])
        self.assertEqual(result["coverage"], "partial")

    @patch.object(MODULE.PROVIDER, "project_coordinates", return_value=["sample/one", "sample/two", "sample/three"])
    @patch.object(MODULE.PROVIDER, "verify_namespace")
    @patch.object(MODULE.PROVIDER, "get_json", return_value={"workflow_runs": []})
    def test_project_offset_selects_a_bounded_run_evidence_window(self, _get, _verify, _projects):
        result = MODULE.inventory("sample", max_projects=1, project_offset=1)
        self.assertEqual([repo["repository"] for repo in result["repositories"]], ["sample/two"])
        self.assertEqual(result["scope"]["project_offset"], 1)
        self.assertEqual(result["scope"]["repository_count_selected"], 1)
        self.assertEqual(result["coverage"], "partial")

    def test_invalid_limits_fail_closed(self):
        with self.assertRaises(MODULE.EvidenceError):
            MODULE.inventory("sample", max_projects=0)

    def test_schema_declares_metadata_only_safety(self):
        schema = json.loads((Path(__file__).resolve().parents[1] /
                             "schema/automation-github-run-evidence.schema.json").read_text())
        self.assertIs(schema["properties"]["safety"]["properties"]["artifact_archives_downloaded"]["const"], False)
        self.assertIs(schema["properties"]["safety"]["properties"]["provider_writes"]["const"], False)
        self.assertIn("project_offset", schema["properties"]["scope"]["required"])
        self.assertIn("job_limit_per_run", schema["properties"]["scope"]["required"])
        self.assertIn("job_coverage", schema["properties"]["repositories"]["items"]["properties"]["runs"]["items"]["required"])


if __name__ == "__main__":
    unittest.main()
