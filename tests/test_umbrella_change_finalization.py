"""Deterministic and fail-closed tests for umbrella change-set planning."""
import copy
import importlib.util
import json
import pathlib
import unittest

MODULE = pathlib.Path(__file__).parents[1] / "scripts" / "umbrella_change_finalization.py"
spec = importlib.util.spec_from_file_location("umbrella_change_finalization", MODULE)
planner = importlib.util.module_from_spec(spec)
spec.loader.exec_module(planner)


def record(rid, kind, **fields):
    identity = {"provider": "github", "repository": "org/repo", "id": rid}
    return {"id": rid, "kind": kind, "identity": identity, **fields}


def snapshot():
    return {
        "schema_version": "1.0",
        "operation_id": "op-umbrella-001",
        "target": {"provider": "github", "repository": "org/repo", "ref": "refs/heads/main", "base_sha": "a" * 40},
        "inventory": {
            "complete": True,
            "pagination_complete": True,
            "records": [
                record("pr-1", "pull_request", state="open", mergeable=True, required_checks="success",
                       approval_required=True, approved=True, base_ref="refs/heads/main", head_ref="refs/heads/feature/pr-1",
                       base_sha="a" * 40, head_sha="b" * 40),
                record("commit-1", "commit", source_ref="refs/heads/feature/pr-1", sha="b" * 40),
                record("issue-1", "issue", completion_criteria=["change is present on target"]),
                record("pr-unrelated", "pull_request", state="open", mergeable=True, required_checks="success",
                       approval_required=False, approved=True, base_ref="refs/heads/main", head_ref="refs/heads/feature/unrelated",
                       base_sha="a" * 40, head_sha="c" * 40),
            ],
        },
        "requested_change_ids": ["pr-1"],
        "relationships": [
            {"from_id": "pr-1", "to_id": "commit-1", "type": "contains_commit",
             "verified": True, "evidence_ref": "evidence:commit-link"},
            {"from_id": "pr-1", "to_id": "issue-1", "type": "closes_issue",
             "verified": True, "evidence_ref": "evidence:closing-reference"},
            {"from_id": "pr-1", "to_id": "pr-unrelated", "type": "references_change",
             "verified": False, "evidence_ref": "untrusted:mention"},
        ],
    }


class UmbrellaPlanTests(unittest.TestCase):
    def test_deterministic_digest_and_order(self):
        data = snapshot()
        first = planner.build_plan(data)
        second = planner.build_plan(copy.deepcopy(data))
        self.assertEqual(first, second)
        self.assertEqual(first["plan_digest"], second["plan_digest"])
        self.assertEqual(first["status"], "plan_only")

    def test_unrelated_record_excluded(self):
        result = planner.build_plan(snapshot())
        self.assertEqual(result["excluded_record_ids"], ["pr-unrelated"])

    def test_only_verified_edges_associate_records(self):
        result = planner.build_plan(snapshot())
        ids = {item["id"] for item in result["selected_records"]}
        self.assertEqual(ids, {"pr-1", "commit-1", "issue-1"})

    def test_issue_stays_open_without_verified_target_incorporation(self):
        result = planner.build_plan(snapshot())
        self.assertEqual(result["issue_reconciliation"][0]["action"], "keep_open")
        self.assertFalse(result["target_incorporation_verified"])

    def test_issue_close_is_only_a_proposal_after_exact_target_evidence(self):
        data = snapshot()
        data["target_incorporation"] = {
            "verified": True, "target_provider": "github", "target_repository": "org/repo",
            "target_ref": "refs/heads/main", "target_base_sha": "a" * 40, "target_sha": "e" * 40,
            "included_change_ids": ["pr-1", "commit-1"], "evidence_ref": "evidence:target-readback"
        }
        result = planner.build_plan(data)
        self.assertEqual(result["issue_reconciliation"][0]["action"], "propose_close_after_separate_authorization")
        self.assertFalse(result["writes_performed"])

    def test_wrong_target_sha_does_not_prove_incorporation(self):
        data = snapshot()
        data["target_incorporation"] = {
            "verified": True, "target_provider": "github", "target_repository": "org/repo",
            "target_ref": "refs/heads/main", "target_base_sha": "a" * 40, "target_sha": "d" * 40,
            "included_change_ids": ["pr-1"], "evidence_ref": "evidence:stale"
        }
        result = planner.build_plan(data)
        self.assertFalse(result["target_incorporation_verified"])
        self.assertEqual(result["issue_reconciliation"][0]["action"], "keep_open")

    def test_missing_checks_are_unknown_not_success(self):
        data = snapshot()
        data["inventory"]["records"][0]["required_checks"] = "missing"
        result = planner.build_plan(data)
        self.assertEqual(result["status"], "insufficient_evidence")
        self.assertTrue(any("required_checks_missing" in item for item in result["unknowns"]))

    def test_failed_checks_block(self):
        data = snapshot()
        data["inventory"]["records"][0]["required_checks"] = "failure"
        result = planner.build_plan(data)
        self.assertEqual(result["status"], "blocked")
        self.assertTrue(result["blockers"])

    def test_incomplete_pagination_rejected(self):
        data = snapshot()
        data["inventory"]["pagination_complete"] = False
        with self.assertRaisesRegex(planner.PlanInputError, "inventory_incomplete"):
            planner.build_plan(data)

    def test_duplicate_provider_identity_rejected(self):
        data = snapshot()
        duplicate = copy.deepcopy(data["inventory"]["records"][0])
        duplicate["id"] = "pr-duplicate-alias"
        data["inventory"]["records"].append(duplicate)
        with self.assertRaisesRegex(planner.PlanInputError, "duplicate_provider_identity"):
            planner.build_plan(data)

    def test_relationship_without_evidence_does_not_associate(self):
        data = snapshot()
        data["relationships"][0]["evidence_ref"] = ""
        result = planner.build_plan(data)
        self.assertEqual(result["excluded_record_ids"], ["commit-1", "pr-unrelated"])

    def test_unknown_requested_change_rejected(self):
        data = snapshot()
        data["requested_change_ids"] = ["missing"]
        with self.assertRaisesRegex(planner.PlanInputError, "requested_change_ids_invalid"):
            planner.build_plan(data)

    def test_plan_is_explicitly_read_only(self):
        result = planner.build_plan(snapshot())
        self.assertEqual(result["mode"], "offline_read_only_plan")
        self.assertIs(result["writes_performed"], False)

    def test_dependency_order_is_topological(self):
        data = snapshot()
        data["relationships"].append({
            "from_id": "pr-1", "to_id": "commit-1", "type": "depends_on",
            "verified": True, "evidence_ref": "evidence:dependency"
        })
        result = planner.build_plan(data)
        self.assertLess(result["dependency_order"].index("commit-1"), result["dependency_order"].index("pr-1"))

    def test_dependency_cycle_blocks_plan(self):
        data = snapshot()
        data["relationships"].extend([
            {"from_id": "pr-1", "to_id": "commit-1", "type": "depends_on", "verified": True, "evidence_ref": "evidence:a"},
            {"from_id": "commit-1", "to_id": "pr-1", "type": "depends_on", "verified": True, "evidence_ref": "evidence:b"}
        ])
        result = planner.build_plan(data)
        self.assertEqual(result["status"], "blocked")
        self.assertIn("dependency_cycle", result["blockers"])

    def test_malformed_target_evidence_fails_closed(self):
        data = snapshot()
        data["target_incorporation"] = {
            "verified": True, "target_provider": "github", "target_repository": "org/repo",
            "target_ref": "refs/heads/main", "target_base_sha": "a" * 40,
            "target_sha": "not-a-sha", "included_change_ids": "pr-1",
            "evidence_ref": "evidence:malformed"
        }
        result = planner.build_plan(data)
        self.assertFalse(result["target_incorporation_verified"])
        self.assertEqual(result["issue_reconciliation"][0]["action"], "keep_open")

    def test_invalid_target_base_sha_rejected(self):
        data = snapshot()
        data["target"]["base_sha"] = "not-a-sha"
        with self.assertRaisesRegex(planner.PlanInputError, "target_base_sha_invalid"):
            planner.build_plan(data)

    def test_stale_source_base_blocks_plan(self):
        data = snapshot()
        data["inventory"]["records"][0]["base_sha"] = "f" * 40
        result = planner.build_plan(data)
        self.assertEqual(result["status"], "blocked")
        self.assertIn("pr-1:stale_base_sha", result["blockers"])

    def test_selected_conflict_blocks_plan(self):
        data = snapshot()
        data["requested_change_ids"] = ["pr-1", "pr-unrelated"]
        data["relationships"].append({
            "from_id": "pr-1", "to_id": "pr-unrelated", "type": "conflicts_with",
            "verified": True, "evidence_ref": "evidence:overlapping-patch"
        })
        result = planner.build_plan(data)
        self.assertEqual(result["status"], "blocked")
        self.assertTrue(any(item.startswith("conflict:") for item in result["blockers"]))

    def test_dependency_does_not_pull_downstream_dependent(self):
        data = snapshot()
        data["relationships"].append({
            "from_id": "pr-unrelated", "to_id": "pr-1", "type": "depends_on",
            "verified": True, "evidence_ref": "evidence:pr-stack"
        })
        result = planner.build_plan(data)
        self.assertNotIn("pr-unrelated", {item["id"] for item in result["selected_records"]})

    def test_target_evidence_rejects_extra_unselected_changes(self):
        data = snapshot()
        data["target_incorporation"] = {
            "verified": True, "target_provider": "github", "target_repository": "org/repo",
            "target_ref": "refs/heads/main", "target_base_sha": "a" * 40, "target_sha": "e" * 40,
            "included_change_ids": ["pr-1", "commit-1", "pr-unrelated"],
            "evidence_ref": "evidence:target-readback"
        }
        result = planner.build_plan(data)
        self.assertFalse(result["target_incorporation_verified"])
        self.assertEqual(result["issue_reconciliation"][0]["action"], "keep_open")

    def test_wrong_target_branch_blocks_plan(self):
        data = snapshot()
        data["inventory"]["records"][0]["base_ref"] = "refs/heads/release"
        result = planner.build_plan(data)
        self.assertEqual(result["status"], "blocked")
        self.assertIn("pr-1:incompatible_target_ref", result["blockers"])


if __name__ == "__main__":
    unittest.main()
