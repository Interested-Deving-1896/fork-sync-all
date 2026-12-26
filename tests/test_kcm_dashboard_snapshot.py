import importlib.util
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

MODULE_PATH = Path(__file__).resolve().parents[1] / "scripts/kcm-dashboard-snapshot.py"
SPEC = importlib.util.spec_from_file_location("kcm_dashboard_snapshot", MODULE_PATH)
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


class DashboardSnapshotTests(unittest.TestCase):
    def setUp(self):
        self.now = datetime(2026, 12, 11, 23, 0, tzinfo=timezone.utc)

    def test_successful_fresh_run_is_healthy(self):
        run = {
            "id": 42, "name": "CI", "status": "completed", "conclusion": "success",
            "updated_at": "2026-12-11T22:59:00Z", "head_sha": "abc123",
            "html_url": "https://github.com/example/repo/actions/runs/42",
            "head_branch": "main", "event": "push",
        }
        result = MODULE.normalize_run(run, self.now)
        self.assertEqual(result["state"], "healthy")
        self.assertFalse(result["stale"])
        self.assertEqual(result["head_sha"], "abc123")

    def test_stale_run_is_unknown_not_green(self):
        run = {"status": "completed", "conclusion": "success", "updated_at": "2026-12-11T19:00:00Z"}
        result = MODULE.normalize_run(run, self.now)
        self.assertEqual(result["state"], "unknown")
        self.assertTrue(result["stale"])

    def test_failed_and_running_states(self):
        failed = MODULE.normalize_run(
            {"status": "completed", "conclusion": "failure", "updated_at": "2026-12-11T22:59:00Z"},
            self.now,
        )
        running = MODULE.normalize_run(
            {"status": "in_progress", "updated_at": "2026-12-11T22:59:00Z"},
            self.now,
        )
        self.assertEqual(failed["state"], "failed")
        self.assertEqual(running["state"], "running")

    def test_snapshot_contains_no_token_or_dispatch_capability(self):
        manifest = MODULE.json.loads(MODULE.MANIFEST.read_text(encoding="utf-8"))
        calls = []
        def fake_get(url, token):
            calls.append(url)
            if url.endswith("/rate_limit"):
                return {"resources": {"core": {"remaining": 100, "limit": 5000, "reset": 1797030000}}}
            return {"workflow_runs": [{
                "id": 1, "name": "test", "status": "completed", "conclusion": "success",
                "updated_at": "2026-12-11T22:59:00Z", "head_sha": "abc",
            }]}
        with patch.object(MODULE, "api_get", side_effect=fake_get):
            result = MODULE.build_snapshot("owner/repo", "not-a-real-token", self.now)
        rendered = MODULE.json.dumps(result)
        self.assertNotIn("not-a-real-token", rendered)
        self.assertNotIn("Authorization", rendered)
        self.assertFalse(result["capabilities"]["dispatch"])
        self.assertFalse(result["capabilities"]["configure"])
        self.assertEqual(len(result["sources"]), len(manifest["workflows"]))
        self.assertEqual(len(calls), len(manifest["workflows"]) + 1)


if __name__ == "__main__":
    unittest.main()
