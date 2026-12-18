import json
import unittest
from pathlib import Path

from fsa_engines.merge_containment.engine import assess

FIXTURE = Path(__file__).parent / "fixtures/merge-containment/workflow-structures.json"


class WorkflowStructureFixtureTests(unittest.TestCase):
    def test_normalized_workflow_ast_exposes_pr_head_checkout_and_secret_writer(self):
        data = json.loads(FIXTURE.read_text())
        workflow = data["workflows"][0]
        self.assertIn("pull_request", workflow["event_triggers"])
        self.assertEqual(workflow["checkout_ref"], "github.event.pull_request.head.sha")
        self.assertIn("scripts/pr-automation.sh", workflow["called_scripts"])
        self.assertEqual(workflow["effective_permissions"]["pull-requests"], "write")
        run_step = next(step for step in workflow["steps"] if step["kind"] == "run")
        self.assertIn("SYNC_TOKEN", run_step["secret_refs"])
        self.assertIn("enablePullRequestAutoMerge", workflow["reachable_writer_operations"])
        route = {
            "route_id": workflow["workflow_id"], "provider": workflow["provider"],
            "operation": "pr_merge", "entrypoints": workflow["event_triggers"],
            "callers": workflow["called_scripts"], "evidence_state": "incomplete",
            "observed_state": "enabled",
            "writer_inventory_complete": workflow["writer_inventory_complete"],
            "alternate_paths_accounted": workflow["alternate_paths_accounted"],
            "permissions_complete": workflow["permissions_complete"],
            "credential_class": "secret-reference-present",
            "source_revision": "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa", "observed_at": "2026-12-16T00:00:00Z", "evidence_expires_at": "2026-12-17T00:00:00Z"
        }
        self.assertEqual(assess(route, now="2026-12-16T01:00:00Z")["disposition"], "unknown")

    def test_read_only_gitlab_structure_can_be_assessed_when_complete(self):
        data = json.loads(FIXTURE.read_text())
        workflow = data["workflows"][1]
        self.assertEqual(workflow["effective_permissions"]["repository"], "read_repository")
        self.assertEqual(workflow["reachable_writer_operations"], [])
        route = {
            "route_id": workflow["workflow_id"], "provider": workflow["provider"],
            "operation": "dispatch_orchestration", "entrypoints": workflow["event_triggers"],
            "callers": workflow["called_scripts"], "evidence_state": "verified",
            "observed_state": "read_only",
            "writer_inventory_complete": workflow["writer_inventory_complete"],
            "alternate_paths_accounted": workflow["alternate_paths_accounted"],
            "permissions_complete": workflow["permissions_complete"],
            "credential_class": "none", "source_revision": "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
            "observed_at": "2026-12-16T00:00:00Z", "evidence_expires_at": "2026-12-17T00:00:00Z"
        }
        self.assertEqual(assess(route, now="2026-12-16T01:00:00Z")["disposition"], "contained")


if __name__ == "__main__":
    unittest.main()
