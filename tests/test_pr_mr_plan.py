import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "pr-mr-plan.py"
FIXTURE = ROOT / "tests" / "fixtures" / "pr-mr-plan-github-to-gitlab.json"
REVERSE_FIXTURE = ROOT / "tests" / "fixtures" / "pr-mr-plan-gitlab-to-github.json"


class PrMrPlannerTests(unittest.TestCase):
    def setUp(self):
        self.payload = json.loads(FIXTURE.read_text(encoding="utf-8"))

    def run_plan(self, payload):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "operation.json"
            path.write_text(json.dumps(payload), encoding="utf-8")
            return subprocess.run(
                [sys.executable, str(SCRIPT), "--input", str(path)],
                capture_output=True, text=True, check=False,
            )

    def test_github_to_gitlab_plan_is_dry_run(self):
        result = self.run_plan(self.payload)
        self.assertEqual(result.returncode, 0, result.stderr)
        plan = json.loads(result.stdout)
        self.assertEqual(plan["action"], "would_create_counterpart")
        self.assertTrue(plan["dry_run"])
        self.assertFalse(plan["execution_enabled"])
        self.assertFalse(plan["mutation_performed"])

    def test_gitlab_to_github_plan_is_dry_run(self):
        payload = json.loads(REVERSE_FIXTURE.read_text(encoding="utf-8"))
        result = self.run_plan(payload)
        self.assertEqual(result.returncode, 0, result.stderr)
        plan = json.loads(result.stdout)
        self.assertEqual(plan["direction"], "gitlab_to_github")
        self.assertEqual(plan["action"], "would_create_counterpart")
        self.assertFalse(plan["mutation_performed"])

    def test_reverse_direction_requires_matching_platforms(self):
        payload = json.loads(json.dumps(self.payload))
        payload["direction"] = "gitlab_to_github"
        self.assertNotEqual(self.run_plan(payload).returncode, 0)

    def test_creation_and_update_must_remain_disabled(self):
        payload = json.loads(json.dumps(self.payload))
        payload["policy"]["allow_create"] = True
        self.assertNotEqual(self.run_plan(payload).returncode, 0)

    def test_dry_run_cannot_be_disabled(self):
        payload = json.loads(json.dumps(self.payload))
        payload["dry_run"] = False
        self.assertNotEqual(self.run_plan(payload).returncode, 0)

    def test_closed_is_not_merged(self):
        payload = json.loads(json.dumps(self.payload))
        payload["source"]["state"] = "closed"
        plan = json.loads(self.run_plan(payload).stdout)
        self.assertIn("distinct from merged", plan["lifecycle_note"])

    def test_merged_never_auto_merges_counterpart(self):
        payload = json.loads(json.dumps(self.payload))
        payload["source"]["state"] = "merged"
        plan = json.loads(self.run_plan(payload).stdout)
        self.assertIn("never merge the counterpart automatically", plan["lifecycle_note"])

    def test_concurrent_changes_are_conflict(self):
        payload = json.loads(json.dumps(self.payload))
        payload["existing_counterpart"] = {
            "platform": "gitlab", "object_number": 44,
            "last_synced_source_sha": "1111111",
            "last_synced_destination_sha": "2222222",
            "current_head_sha": "3333333",
        }
        plan = json.loads(self.run_plan(payload).stdout)
        self.assertEqual(plan["action"], "conflict")

    def test_unchanged_source_is_noop(self):
        payload = json.loads(json.dumps(self.payload))
        payload["existing_counterpart"] = {
            "platform": "gitlab", "object_number": 44,
            "last_synced_source_sha": payload["source"]["head_sha"],
            "last_synced_destination_sha": "2222222",
            "current_head_sha": "2222222",
        }
        plan = json.loads(self.run_plan(payload).stdout)
        self.assertEqual(plan["action"], "no_op")


if __name__ == "__main__":
    unittest.main()
