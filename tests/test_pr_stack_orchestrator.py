"""Offline tests for the provider-neutral PR/MR stack planner."""
import importlib.util
import pathlib
import unittest

MODULE = pathlib.Path(__file__).parents[1] / "scripts" / "pr_stack_orchestrator.py"
spec = importlib.util.spec_from_file_location("pr_stack_orchestrator", MODULE)
planner = importlib.util.module_from_spec(spec)
spec.loader.exec_module(planner)


def item(ident, dependencies=None, **updates):
    value = {
        "id": ident, "provider": "github", "repository": "owner/repo",
        "source_branch": f"feature/{ident}", "target_branch": "main",
        "head_sha": (ident * 40)[:40], "base_sha": "b" * 40,
        "dependencies": dependencies or [], "discovery_complete": True,
        "topology_complete": True, "checks": "success", "reviews": "success",
        "codeowners": "success", "branch_protection": "success",
        "mergeable": True, "provider_merge_supported": True, "conflict": False,
    }
    value.update(updates)
    return value


def payload(items, complete=True):
    return {
        "schema_version": "1", "inventory_complete": complete,
        "target": {"provider": "github", "repository": "owner/repo", "branch": "main", "base_sha": "b" * 40},
        "change_requests": items,
    }


class StackPlannerTests(unittest.TestCase):
    def test_deterministic_topological_order(self):
        a = planner.build_plan(payload([item("c", [{"id": "a", "kind": "explicit"}]), item("b"), item("a")]))
        b = planner.build_plan(payload([item("a"), item("c", [{"id": "a", "kind": "explicit"}]), item("b")]))
        self.assertEqual([x["id"] for x in a["sequential_component_plan"]], ["a", "b", "c"])
        self.assertEqual(a["plan_sha256"], b["plan_sha256"])

    def test_sequential_plan_revalidates_and_requires_authorization(self):
        result = planner.build_plan(payload([item("a"), item("b", [{"id": "a", "kind": "explicit"}])]))
        self.assertTrue(all(x["revalidation_required_before_each_merge"] for x in result["sequential_component_plan"]))
        self.assertTrue(all(x["authorization"] == "fresh_operation_bound_1011_required" for x in result["sequential_component_plan"]))
        self.assertFalse(result["execution_performed"])

    def test_umbrella_is_draft_only_and_preserves_components(self):
        umbrella = planner.build_plan(payload([item("a"), item("b", [{"id": "a", "kind": "explicit"}])]))["umbrella_integration_plan"]
        self.assertEqual(umbrella["status"], "candidate_ready_for_draft_review")
        self.assertTrue(umbrella["draft_only"])
        self.assertTrue(umbrella["component_requests_remain_open_unchanged"])
        self.assertTrue(umbrella["combined_head_checks_required"])

    def test_cycle_blocks_both_modes(self):
        result = planner.build_plan(payload([
            item("a", [{"id": "b", "kind": "explicit"}]), item("b", [{"id": "a", "kind": "explicit"}])
        ]))
        self.assertIn("dependency_cycle", result["umbrella_integration_plan"]["blockers"])
        self.assertEqual([x["id"] for x in result["sequential_component_plan"]], ["a", "b"])
        self.assertTrue(all(x["status"] == "blocked" for x in result["sequential_component_plan"]))

    def test_missing_dependency_blocks(self):
        result = planner.build_plan(payload([item("a", [{"id": "missing", "kind": "explicit"}])]))
        self.assertTrue(any("missing_dependency" in x for x in result["umbrella_integration_plan"]["blockers"]))

    def test_unreviewed_inferred_dependency_blocks(self):
        result = planner.build_plan(payload([
            item("a", [{"id": "b", "kind": "inferred", "evidence": "branch-name"}]), item("b")
        ]))
        self.assertTrue(any("unreviewed_inferred_dependency" in x for x in result["umbrella_integration_plan"]["blockers"]))

    def test_pending_checks_block(self):
        result = planner.build_plan(payload([item("a", checks="pending")]))
        self.assertEqual(result["sequential_component_plan"][0]["status"], "blocked")
        self.assertEqual(result["umbrella_integration_plan"]["status"], "blocked")

    def test_incomplete_inventory_blocks(self):
        result = planner.build_plan(payload([item("a")], complete=False))
        self.assertIn("inventory_incomplete", result["umbrella_integration_plan"]["blockers"])

    def test_base_mismatch_blocks(self):
        result = planner.build_plan(payload([item("a", base_sha="c" * 40)]))
        self.assertTrue(any("base_sha_mismatch" in x for x in result["umbrella_integration_plan"]["blockers"]))

    def test_target_provider_or_repository_mismatch_blocks(self):
        result = planner.build_plan(payload([item("a", provider="gitlab")]))
        self.assertTrue(any("target_provider_mismatch" in x for x in result["umbrella_integration_plan"]["blockers"]))
        result = planner.build_plan(payload([item("a", repository="other/repo")]))
        self.assertTrue(any("target_repository_mismatch" in x for x in result["umbrella_integration_plan"]["blockers"]))

    def test_invalid_git_object_ids_rejected(self):
        with self.assertRaises(planner.PlanError):
            planner.build_plan(payload([item("a", head_sha="not-a-sha")]))
        with self.assertRaises(planner.PlanError):
            planner.build_plan(payload([item("a")], complete=True) | {"target": {"provider": "github", "repository": "owner/repo", "branch": "main", "base_sha": "z" * 40}})

    def test_conflict_and_missing_review_evidence_block(self):
        result = planner.build_plan(payload([item("a", conflict=True)]))
        self.assertIn("conflict", result["sequential_component_plan"][0]["blockers"])
        result = planner.build_plan(payload([item("a", reviews=None)]))
        self.assertIn("reviews:unknown", result["sequential_component_plan"][0]["blockers"])

    def test_duplicate_ids_rejected(self):
        with self.assertRaises(planner.PlanError):
            planner.build_plan(payload([item("a"), item("a")]))

    def test_empty_or_wrong_schema_rejected(self):
        with self.assertRaises(planner.PlanError):
            planner.build_plan({"schema_version": "2"})
        with self.assertRaises(planner.PlanError):
            planner.build_plan(payload([]))


if __name__ == "__main__":
    unittest.main()
