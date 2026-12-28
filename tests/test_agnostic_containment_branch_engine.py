import copy
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import agnostic_containment_branch_engine as engine


def request():
    return {
        "plan_id": "containment-001",
        "repository": "Interested-Deving-1896/fork-sync-all",
        "base_branch": "main",
        "base_sha": "a" * 40,
        "branch_name": "contain/incident-001",
        "authorization": {
            "reference": "issue:1011#comment-8164920767",
            "decision": "authorized",
            "scope": ["dedicated-branch", "draft-pr", "offline-tests"],
        },
        "allowed_paths": ["docs/incident.md", "scripts/containment.py"],
        "changes": [
            {"path": "scripts/containment.py", "action": "add_file", "reason": "offline planner"},
            {"path": "docs/incident.md", "action": "add_file", "reason": "operator guidance"},
        ],
    }


class ContainmentBranchPlanTests(unittest.TestCase):
    def test_plan_is_read_only_and_does_not_grant_authority(self):
        plan = engine.build_plan(request())
        self.assertTrue(plan["read_only"])
        self.assertFalse(plan["authorization_verified"])
        self.assertTrue(plan["authorization_verification_required"])
        self.assertFalse(plan["branch_creation_enabled"])
        self.assertFalse(plan["commit_creation_enabled"])
        self.assertFalse(plan["pull_request_creation_enabled"])
        self.assertFalse(plan["provider_access_enabled"])
        self.assertFalse(plan["side_effects_enabled"])
        self.assertTrue(all(value is False for value in plan["capabilities"].values()))

    def test_digest_is_deterministic(self):
        first = engine.build_plan(request())
        second = engine.build_plan(request())
        self.assertEqual(first["plan_digest"], second["plan_digest"])

    def test_change_order_does_not_change_digest(self):
        first = request()
        second = request()
        second["changes"].reverse()
        self.assertEqual(engine.build_plan(first)["plan_digest"],
                         engine.build_plan(second)["plan_digest"])

    def test_change_outside_allowlist_is_rejected(self):
        item = request()
        item["changes"][0]["path"] = "unlisted.txt"
        with self.assertRaisesRegex(ValueError, "allowlist"):
            engine.build_plan(item)

    def test_path_traversal_is_rejected(self):
        item = request()
        item["allowed_paths"] = ["../escape"]
        with self.assertRaisesRegex(ValueError, "unsafe"):
            engine.build_plan(item)

    def test_absolute_path_is_rejected(self):
        item = request()
        item["allowed_paths"] = ["/etc/passwd"]
        with self.assertRaisesRegex(ValueError, "repository-relative"):
            engine.build_plan(item)

    def test_duplicate_change_path_is_rejected(self):
        item = request()
        item["changes"].append(copy.deepcopy(item["changes"][0]))
        with self.assertRaisesRegex(ValueError, "duplicate"):
            engine.build_plan(item)

    def test_unknown_action_is_rejected(self):
        item = request()
        item["changes"][0]["action"] = "merge"
        with self.assertRaisesRegex(ValueError, "unsupported"):
            engine.build_plan(item)

    def test_missing_authorization_decision_fails_closed(self):
        item = request()
        item["authorization"]["decision"] = "pending"
        with self.assertRaisesRegex(ValueError, "not explicitly authorized"):
            engine.build_plan(item)

    def test_missing_authorization_reference_fails_closed(self):
        item = request()
        item["authorization"].pop("reference")
        with self.assertRaisesRegex(ValueError, "authorization.reference"):
            engine.build_plan(item)

    def test_malformed_base_sha_is_rejected(self):
        item = request()
        item["base_sha"] = "abc"
        with self.assertRaisesRegex(ValueError, "full 40"):
            engine.build_plan(item)

    def test_base_and_containment_branch_must_differ(self):
        item = request()
        item["branch_name"] = "main"
        with self.assertRaisesRegex(ValueError, "must differ"):
            engine.build_plan(item)

    def test_forbidden_capability_cannot_be_enabled(self):
        item = request()
        item["capabilities"] = {"deploy": True}
        with self.assertRaisesRegex(ValueError, "must remain disabled"):
            engine.build_plan(item)

    def test_unrecognized_capability_is_rejected(self):
        item = request()
        item["capabilities"] = {"invented_writer": True}
        with self.assertRaisesRegex(ValueError, "unknown capability flags"):
            engine.build_plan(item)


if __name__ == "__main__":
    unittest.main()
