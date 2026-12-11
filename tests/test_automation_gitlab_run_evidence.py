import importlib.util
import json
import unittest
from pathlib import Path
from unittest.mock import patch

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "automation-gitlab-run-evidence.py"
SPEC = importlib.util.spec_from_file_location("automation_gitlab_run_evidence", SCRIPT)
MODULE = importlib.util.module_from_spec(SPEC)
assert SPEC and SPEC.loader
SPEC.loader.exec_module(MODULE)


class GitLabRunEvidenceTests(unittest.TestCase):
    @patch.object(MODULE.PROVIDER, "project_coordinates", return_value=["group/project"])
    @patch.object(MODULE.PROVIDER, "verify_namespace")
    @patch.object(MODULE.PROVIDER, "get_json")
    def test_collects_pipeline_job_and_artifact_metadata(self, get_json, _verify, projects):
        get_json.side_effect = [
            [{
                "id": 100, "iid": 4, "project_id": 22, "sha": "a" * 40,
                "ref": "main", "status": "success", "source": "push",
                "created_at": "2026-12-01T00:00:00Z", "updated_at": "2026-12-01T00:02:00Z",
                "started_at": "2026-12-01T00:00:05Z", "finished_at": "2026-12-01T00:02:00Z",
                "duration": 115.0, "queued_duration": 5.0,
                "web_url": "https://gitlab.com/group/project/-/pipelines/100",
            }],
            [{
                "id": 200, "name": "test", "stage": "test", "status": "success",
                "failure_reason": None, "created_at": "2026-12-01T00:00:05Z",
                "started_at": "2026-12-01T00:00:10Z", "finished_at": "2026-12-01T00:01:00Z",
                "duration": 50.0, "queued_duration": 5.0,
                "web_url": "https://gitlab.com/group/project/-/jobs/200",
                "artifacts_file": {"filename": "artifacts.zip", "size": 2048},
                "runner": None,
                "artifacts": [{"file_type": "archive", "filename": "reports.zip",
                               "size": 1024, "file_format": "zip"}],
                "user": {"username": "must-not-be-exported"},
            }],
        ]
        result = MODULE.inventory("group", include_subgroups=True)
        projects.assert_called_once_with("gitlab", "", "group", True)
        pipeline = result["repositories"][0]["pipelines"][0]
        self.assertEqual(pipeline["id"], 100)
        self.assertEqual(pipeline["jobs"][0]["artifacts"][0]["filename"], "reports.zip")
        self.assertFalse(pipeline["jobs"][0]["runner_assigned"])
        self.assertFalse(result["safety"]["artifact_archives_downloaded"])
        self.assertFalse(result["safety"]["pipeline_variables_collected"])
        self.assertNotIn("must-not-be-exported", json.dumps(result))
        self.assertEqual(result["coverage"], "complete-for-visible-repositories")

    @patch.object(MODULE.PROVIDER, "project_coordinates", return_value=["group/project"])
    @patch.object(MODULE.PROVIDER, "verify_namespace")
    @patch.object(MODULE.PROVIDER, "get_json", side_effect=MODULE.PROVIDER.ProviderError("denied"))
    def test_inaccessible_pipeline_inventory_is_partial(self, _get, _verify, _projects):
        result = MODULE.inventory("group")
        self.assertEqual(result["coverage"], "partial")
        self.assertEqual(result["failures"][0]["status"], "inaccessible-or-unverified")

    @patch.object(MODULE.PROVIDER, "project_coordinates", return_value=["group/project"])
    @patch.object(MODULE.PROVIDER, "verify_namespace")
    @patch.object(MODULE.PROVIDER, "get_json")
    def test_job_api_failure_is_explicit(self, get_json, _verify, _projects):
        get_json.side_effect = [
            [{"id": 100, "status": "success"}],
            MODULE.PROVIDER.ProviderError("job metadata denied"),
        ]
        result = MODULE.inventory("group")
        pipeline = result["repositories"][0]["pipelines"][0]
        self.assertFalse(pipeline["job_coverage"]["complete"])
        self.assertIn("denied", pipeline["job_coverage"]["error"])
        self.assertEqual(result["coverage"], "partial")

    @patch.object(MODULE.PROVIDER, "project_coordinates", return_value=["group/project"])
    @patch.object(MODULE.PROVIDER, "verify_namespace")
    @patch.object(MODULE.PROVIDER, "get_json")
    def test_pipeline_limit_is_reported_as_partial(self, get_json, _verify, _projects):
        get_json.return_value = [{"id": 1}, {"id": 2}, {"id": 3}]
        result = MODULE.inventory("group", max_pipelines_per_project=2)
        self.assertEqual(len(result["repositories"][0]["pipelines"]), 2)
        self.assertTrue(result["repositories"][0]["coverage"]["pipeline_limit_reached"])
        self.assertEqual(result["coverage"], "partial")

    @patch.object(MODULE.PROVIDER, "project_coordinates", return_value=["group/one", "group/two", "group/three"])
    @patch.object(MODULE.PROVIDER, "verify_namespace")
    @patch.object(MODULE.PROVIDER, "get_json", return_value=[])
    def test_project_offset_selects_a_bounded_pipeline_evidence_window(self, _get, _verify, _projects):
        result = MODULE.inventory("group", max_projects=1, project_offset=1)
        self.assertEqual([repo["repository"] for repo in result["repositories"]], ["group/two"])
        self.assertEqual(result["scope"]["project_offset"], 1)
        self.assertEqual(result["scope"]["repository_count_selected"], 1)
        self.assertEqual(result["coverage"], "partial")

    def test_invalid_limits_fail_closed(self):
        with self.assertRaises(MODULE.EvidenceError):
            MODULE.inventory("group", max_jobs_per_pipeline=0)

    def test_schema_declares_read_only_safety(self):
        schema = json.loads((Path(__file__).resolve().parents[1] /
                             "schema/automation-gitlab-run-evidence.schema.json").read_text())
        self.assertIs(schema["properties"]["safety"]["properties"]["job_logs_downloaded"]["const"], False)
        self.assertIs(schema["properties"]["safety"]["properties"]["provider_writes"]["const"], False)
        self.assertIn("project_offset", schema["properties"]["scope"]["required"])
        self.assertIn("runner_assigned", schema["properties"]["repositories"]["items"]["properties"]["pipelines"]["items"]["properties"]["jobs"]["items"]["required"])


if __name__ == "__main__":
    unittest.main()
