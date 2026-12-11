import importlib.util
import json
import unittest
from pathlib import Path
from unittest.mock import patch

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "automation-forge-run-evidence.py"
SPEC = importlib.util.spec_from_file_location("automation_forge_run_evidence", SCRIPT)
MODULE = importlib.util.module_from_spec(SPEC)
assert SPEC and SPEC.loader
SPEC.loader.exec_module(MODULE)


class ForgeRunEvidenceTests(unittest.TestCase):
    @patch.object(MODULE.PROVIDER, "validate_scope")
    @patch.object(MODULE.PROVIDER, "project_coordinates", return_value=["org/project"])
    @patch.object(MODULE.PROVIDER, "verify_namespace")
    @patch.object(MODULE.PROVIDER, "get_json")
    def test_collects_runs_jobs_steps_and_artifact_metadata(self, get_json, _verify, projects, _scope):
        get_json.side_effect = [
            {"workflow_runs": [{
                "id": 100, "run_number": 8, "run_attempt": 1, "display_title": "CI",
                "path": ".forgejo/workflows/ci.yml", "event": "push", "status": "success",
                "conclusion": "success", "head_branch": "main", "head_sha": "a" * 40,
                "created_at": "2026-12-01T00:00:00Z", "updated_at": "2026-12-01T00:02:00Z",
                "started_at": "2026-12-01T00:00:05Z", "html_url": "https://git.example/org/project/actions/runs/100",
                "actor": {"login": "must-not-be-exported"},
            }]},
            {"jobs": [{
                "id": 200, "name": "test", "status": "success", "conclusion": "success",
                "started_at": "2026-12-01T00:00:10Z", "completed_at": "2026-12-01T00:01:00Z",
                "runner_id": 99, "runner_name": "private-runner",
                "steps": [{"number": 1, "name": "secret step label", "status": "completed",
                           "conclusion": "success"}],
            }]},
            {"artifacts": [{
                "id": 300, "name": "reports", "size_in_bytes": 1024, "expired": False,
                "created_at": "2026-12-01T00:01:00Z", "expires_at": "2026-12-31T00:01:00Z",
                "archive_download_url": "https://git.example/private-download",
            }]},
        ]
        result = MODULE.inventory("org", "forgejo", "https://git.example")
        projects.assert_called_once_with("forgejo", "https://git.example", "org", False)
        run = result["repositories"][0]["runs"][0]
        self.assertEqual(run["id"], 100)
        self.assertEqual(run["path"], ".forgejo/workflows/ci.yml")
        self.assertEqual(run["jobs"][0]["steps"][0]["number"], 1)
        self.assertEqual(run["artifacts"][0]["name"], "reports")
        self.assertFalse(result["safety"]["artifact_archives_downloaded"])
        self.assertFalse(result["safety"]["runner_identifiers_collected"])
        self.assertNotIn("must-not-be-exported", json.dumps(result))
        self.assertNotIn("private-runner", json.dumps(result))
        self.assertNotIn("secret step label", json.dumps(result))
        self.assertNotIn("private-download", json.dumps(result))
        self.assertEqual(result["coverage"], "complete-for-visible-repositories")

    @patch.object(MODULE.PROVIDER, "validate_scope")
    @patch.object(MODULE.PROVIDER, "project_coordinates", return_value=["org/project"])
    @patch.object(MODULE.PROVIDER, "verify_namespace")
    @patch.object(MODULE.PROVIDER, "get_json", side_effect=MODULE.PROVIDER.ProviderError("denied"))
    def test_inaccessible_run_inventory_is_partial(self, _get, _verify, _projects, _scope):
        result = MODULE.inventory("org", "gitea", "https://git.example")
        self.assertEqual(result["coverage"], "partial")
        self.assertEqual(result["failures"][0]["status"], "inaccessible-or-unverified")

    @patch.object(MODULE.PROVIDER, "validate_scope")
    @patch.object(MODULE.PROVIDER, "project_coordinates", return_value=["org/project"])
    @patch.object(MODULE.PROVIDER, "verify_namespace")
    @patch.object(MODULE.PROVIDER, "get_json")
    def test_job_and_artifact_api_failures_are_explicit(self, get_json, _verify, _projects, _scope):
        get_json.side_effect = [
            {"workflow_runs": [{"id": 10, "status": "success"}]},
            MODULE.PROVIDER.ProviderError("jobs unavailable"),
            MODULE.PROVIDER.ProviderError("artifacts unavailable"),
        ]
        result = MODULE.inventory("org", "gitea", "https://git.example")
        run = result["repositories"][0]["runs"][0]
        self.assertFalse(run["job_coverage"]["complete"])
        self.assertFalse(run["artifact_coverage"]["complete"])
        self.assertEqual(result["coverage"], "partial")

    @patch.object(MODULE.PROVIDER, "validate_scope")
    @patch.object(MODULE.PROVIDER, "project_coordinates", return_value=["org/project"])
    @patch.object(MODULE.PROVIDER, "verify_namespace")
    @patch.object(MODULE.PROVIDER, "get_json")
    def test_run_limit_is_reported_as_partial(self, get_json, _verify, _projects, _scope):
        get_json.return_value = {"workflow_runs": [{"id": 1}, {"id": 2}, {"id": 3}]}
        result = MODULE.inventory("org", "codeberg", max_runs_per_project=2)
        self.assertEqual(len(result["repositories"][0]["runs"]), 2)
        self.assertTrue(result["repositories"][0]["coverage"]["run_limit_reached"])
        self.assertEqual(result["coverage"], "partial")

    @patch.object(MODULE.PROVIDER, "validate_scope")
    @patch.object(MODULE.PROVIDER, "project_coordinates", return_value=["org/one", "org/two", "org/three"])
    @patch.object(MODULE.PROVIDER, "verify_namespace")
    @patch.object(MODULE.PROVIDER, "get_json", return_value={"workflow_runs": []})
    def test_project_offset_selects_bounded_window(self, _get, _verify, _projects, _scope):
        result = MODULE.inventory("org", "forgejo", "https://git.example",
                                  max_projects=1, project_offset=1)
        self.assertEqual([r["repository"] for r in result["repositories"]], ["org/two"])
        self.assertEqual(result["scope"]["project_offset"], 1)
        self.assertEqual(result["coverage"], "partial")

    def test_invalid_platform_limits_and_repository_coordinates_fail_closed(self):
        with self.assertRaises(MODULE.EvidenceError):
            MODULE.inventory("org", "github")
        with self.assertRaises(MODULE.EvidenceError):
            MODULE.inventory("org", "gitea", "https://git.example", max_jobs_per_run=0)
        with self.assertRaises(MODULE.EvidenceError):
            MODULE._repo_path("nested/org/project")

    def test_schema_declares_read_only_safety(self):
        schema = json.loads((Path(__file__).resolve().parents[1] /
                             "schema/automation-forge-run-evidence.schema.json").read_text())
        safety = schema["properties"]["safety"]["properties"]
        self.assertIs(safety["artifact_archives_downloaded"]["const"], False)
        self.assertIs(safety["provider_writes"]["const"], False)
        self.assertIn("project_offset", schema["properties"]["scope"]["required"])


if __name__ == "__main__":
    unittest.main()
