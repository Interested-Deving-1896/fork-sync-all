import unittest

from scripts.agnostic_workflow_compute import (
    assess_recompute, digest, plan_compute, review_pr_event_paths, review_workflow,
)


class WorkflowReviewTests(unittest.TestCase):
    def test_write_all_and_privileged_trigger_are_flagged(self):
        result = review_workflow(
            {"name": "unsafe", "on": {"pull_request_target": {}},
             "permissions": "write-all", "jobs": {"review": {"steps": []}}},
            source_revision="a" * 40,
        )
        self.assertEqual(result.verdict, "unsafe")
        self.assertIn("PR-EVENT-001", {item.rule_id for item in result.findings})
        self.assertIn("WF-PERM-001", {item.rule_id for item in result.findings})

    def test_shell_interpolation_is_flagged(self):
        result = review_workflow(
            {"name": "inject", "on": ["pull_request"], "jobs": {
                "test": {"steps": [{"run": "echo ${{ github.event.issue.title }}"}]}}},
            source_revision="b" * 40,
        )
        self.assertIn("PR-INJECT-001", {item.rule_id for item in result.findings})

    def test_secret_values_are_never_needed(self):
        result = review_workflow(
            {"name": "secret-ref", "on": ["push"], "jobs": {
                "job": {"steps": [{"run": "tool", "env": {"TOKEN": "${{ secrets.TOKEN }}"}}]}}},
            source_revision="c" * 40,
        )
        self.assertIn("WF-SECRET-REF-001", {item.rule_id for item in result.findings})

    def test_missing_or_empty_trigger_declaration_is_unknown(self):
        for workflow in (
            {"name": "missing-trigger", "jobs": {"x": {"steps": []}}},
            {"name": "empty-trigger", "on": [], "jobs": {"x": {"steps": []}}},
            {"name": "malformed-trigger", "on": 7, "jobs": {"x": {"steps": []}}},
        ):
            result = review_workflow(workflow, source_revision="9" * 40)
            self.assertEqual(result.verdict, "unknown")
            self.assertFalse(result.coverage_complete)

    def test_trigger_collections_with_non_string_entries_are_unknown(self):
        for trigger in (["push", 7], {"push": None, 7: None}, ["push", ""]):
            result = review_workflow(
                {"name": "malformed-trigger", "on": trigger,
                 "permissions": "read-all", "jobs": {"x": {"steps": []}}},
                source_revision="a" * 40,
            )
            self.assertEqual(result.verdict, "unknown")
            self.assertFalse(result.coverage_complete)

    def test_job_without_steps_or_reusable_workflow_is_unknown(self):
        result = review_workflow(
            {"name": "empty-job", "on": ["push"],
             "permissions": "read-all", "jobs": {"build": {}}},
            source_revision="c" * 40,
        )
        self.assertEqual(result.verdict, "unknown")
        self.assertFalse(result.coverage_complete)
        self.assertTrue(any("neither steps nor a reusable workflow call" in note
                            for note in result.coverage_notes))

    def test_empty_jobs_mapping_is_unknown(self):
        result = review_workflow(
            {"name": "empty-jobs", "on": ["push"],
             "permissions": "read-all", "jobs": {}},
            source_revision="b" * 40,
        )
        self.assertEqual(result.verdict, "unknown")
        self.assertFalse(result.coverage_complete)
        self.assertTrue(any("jobs graph is missing, empty, or malformed"
                            in note for note in result.coverage_notes))

    def test_empty_pr_event_graph_is_unknown(self):
        result = review_pr_event_paths([], source_revision="a" * 40, graph_complete=True)
        self.assertEqual(result.verdict, "unknown")
        self.assertFalse(result.coverage_complete)
        self.assertTrue(any("graph is empty" in note for note in result.coverage_notes))

    def test_malformed_pr_event_graph_entry_is_unknown(self):
        result = review_pr_event_paths(
            [{"name": "valid", "on": ["push"], "jobs": {"x": {"steps": []}}}, None],
            source_revision="b" * 40, graph_complete=True)
        self.assertEqual(result.verdict, "unknown")
        self.assertFalse(result.coverage_complete)
        self.assertTrue(any("malformed" in note for note in result.coverage_notes))

    def test_incomplete_graph_never_returns_clean_verdict(self):
        result = review_workflow({"name": "partial", "on": ["push"]},
                                 source_revision="d" * 40, graph_complete=False)
        self.assertEqual(result.verdict, "unknown")
        self.assertFalse(result.coverage_complete)

    def test_review_is_deterministic(self):
        workflow = {"name": "ok", "on": ["push"], "permissions": {"contents": "read"},
                    "jobs": {"x": {"steps": [{"uses": "actions/checkout@v4"}]}}}
        self.assertEqual(review_workflow(workflow, source_revision="e" * 40).subject_digest,
                         review_workflow(workflow, source_revision="e" * 40).subject_digest)

    def test_job_level_write_permissions_are_flagged(self):
        result = review_workflow(
            {"name": "job-writer", "on": ["push"], "permissions": {"contents": "read"},
             "jobs": {"publish": {"permissions": {"packages": "write"}, "steps": []}}},
            source_revision="1" * 40,
        )
        self.assertIn("WF-JOB-PERM-002", {item.rule_id for item in result.findings})

    def test_workflow_and_action_input_secret_references_are_found(self):
        result = review_workflow(
            {"name": "secret-scan", "on": ["push"],
             "env": {"GLOBAL_TOKEN": "${{ secrets.GLOBAL_TOKEN }}"},
             "jobs": {"x": {"steps": [{"uses": "example/action@v1",
                                         "with": {"token": "${{ secrets.ACTION_TOKEN }}"}}]} }},
            source_revision="2" * 40,
        )
        self.assertEqual(
            len([item for item in result.findings if item.rule_id == "WF-SECRET-REF-001"]), 2
        )

    def test_inherited_repository_permissions_are_unknown(self):
        result = review_workflow(
            {"name": "inherited", "on": ["push"],
             "jobs": {"x": {"steps": [{"run": "echo safe"}]}}},
            source_revision="5" * 40,
        )
        self.assertEqual(result.verdict, "unknown")
        self.assertTrue(any("repository defaults" in note for note in result.coverage_notes))

    def test_read_all_permissions_are_understood(self):
        result = review_workflow(
            {"name": "read-only", "on": ["push"], "permissions": "read-all",
             "jobs": {"x": {"steps": []}}},
            source_revision="a" * 40,
        )
        self.assertEqual(result.verdict, "no-findings")
        self.assertTrue(result.coverage_complete)

    def test_null_workflow_permissions_are_unknown(self):
        result = review_workflow(
            {"name": "null-permissions", "on": ["push"],
             "permissions": None, "jobs": {"x": {"steps": []}}},
            source_revision="c" * 40,
        )
        self.assertEqual(result.verdict, "unknown")
        self.assertFalse(result.coverage_complete)
        self.assertTrue(any("workflow permissions" in note
                            for note in result.coverage_notes))

    def test_unknown_permission_scope_name_is_unknown(self):
        result = review_workflow(
            {"name": "unknown-scope", "on": ["push"],
             "permissions": {"contents": "read", "administration": "write"},
             "jobs": {"x": {"steps": []}}},
            source_revision="d" * 40,
        )
        self.assertEqual(result.verdict, "unknown")
        self.assertFalse(result.coverage_complete)
        self.assertTrue(any("unsupported scope" in note
                            for note in result.coverage_notes))

    def test_null_job_permissions_are_unknown(self):
        result = review_workflow(
            {"name": "null-job-permissions", "on": ["push"],
             "permissions": {"contents": "read"},
             "jobs": {"x": {"permissions": None, "steps": []}}},
            source_revision="e" * 40,
        )
        self.assertEqual(result.verdict, "unknown")
        self.assertFalse(result.coverage_complete)
        self.assertTrue(any("jobs.x.permissions" in note
                            for note in result.coverage_notes))

    def test_invalid_permission_scope_is_unknown(self):
        result = review_workflow(
            {"name": "bad-scope", "on": ["push"],
             "permissions": {"contents": "admin"},
             "jobs": {"x": {"steps": []}}},
            source_revision="b" * 40,
        )
        self.assertEqual(result.verdict, "unknown")
        self.assertFalse(result.coverage_complete)
        self.assertTrue(any("unsupported scope" in note for note in result.coverage_notes))

    def test_non_mapping_job_step_entries_are_unknown(self):
        result = review_workflow(
            {"name": "bad-step-entry", "on": ["push"],
             "permissions": {"contents": "read"},
             "jobs": {"x": {"steps": [{"run": "echo safe"}, None]}}},
            source_revision="6" * 40,
        )
        self.assertEqual(result.verdict, "unknown")
        self.assertFalse(result.coverage_complete)
        self.assertTrue(any("malformed non-mapping" in note
                            for note in result.coverage_notes))

    def test_malformed_job_steps_are_unknown(self):
        result = review_workflow(
            {"name": "bad-steps", "on": ["push"],
             "permissions": {"contents": "read"},
             "jobs": {"x": {"steps": {"run": "echo unsafe"}}}},
            source_revision="6" * 40,
        )
        self.assertEqual(result.verdict, "unknown")
        self.assertFalse(result.coverage_complete)
        self.assertTrue(any("steps is not a list" in note for note in result.coverage_notes))

    def test_malformed_job_permissions_are_unknown(self):
        result = review_workflow(
            {"name": "bad-permissions", "on": ["push"],
             "permissions": {"contents": "read"},
             "jobs": {"x": {"permissions": ["write-all"], "steps": []}}},
            source_revision="7" * 40,
        )
        self.assertEqual(result.verdict, "unknown")
        self.assertFalse(result.coverage_complete)
        self.assertTrue(any("permissions declaration" in note for note in result.coverage_notes))

    def test_environment_protection_evidence_is_unknown(self):
        result = review_workflow(
            {"name": "environment", "on": ["push"],
             "permissions": {"contents": "read"},
             "jobs": {"deploy": {"environment": "production", "steps": []}}},
            source_revision="8" * 40,
        )
        self.assertEqual(result.verdict, "unknown")
        self.assertFalse(result.coverage_complete)
        self.assertTrue(any("protection evidence is external" in note
                            for note in result.coverage_notes))

    def test_non_object_revision_is_unknown(self):
        result = review_workflow(
            {"name": "mutable", "on": ["push"], "jobs": {"x": {"steps": []}}},
            source_revision="main",
        )
        self.assertEqual(result.verdict, "unknown")
        self.assertFalse(result.coverage_complete)

    def test_reusable_workflow_without_transitive_graph_is_unknown(self):
        result = review_workflow(
            {"name": "caller", "on": ["push"], "jobs": {"call": {"uses": "org/repo/.github/workflows/ci.yml@main"}}},
            source_revision="3" * 40,
        )
        self.assertEqual(result.verdict, "unknown")
        self.assertTrue(any("reusable workflow" in note for note in result.coverage_notes))

    def test_event_interpolation_before_checkout_is_flagged(self):
        result = review_workflow(
            {"name": "pr", "on": ["pull_request"], "jobs": {"test": {"steps": [
                {"run": "echo ${{ github.event.issue.title }}"},
                {"uses": "actions/checkout@v4"},
            ]}}},
            source_revision="4" * 40,
        )
        self.assertIn("PR-ORDER-001", {item.rule_id for item in result.findings})

    def test_non_string_job_identifier_makes_workflow_coverage_unknown(self):
        result = review_workflow(
            {"on": ["push"], "jobs": {7: {"steps": [{"run": "echo safe"}]}}},
            source_revision="a" * 40,
        )
        self.assertEqual(result.verdict, "unknown")
        self.assertFalse(result.coverage_complete)
        self.assertIn("jobs graph contains a non-string or blank job identifier",
                      result.coverage_notes)

    def test_pr_review_uses_shared_workflow_evaluator(self):
        result = review_pr_event_paths(
            [{"name": "target", "on": ["pull_request_target"], "permissions": {"contents": "read"}, "jobs": {"x": {"steps": []}}}],
            source_revision="f" * 40, graph_complete=True)
        self.assertEqual(result.verdict, "unsafe")


    def test_non_mapping_workflow_snapshot_is_unknown(self):
        result = review_workflow(None, source_revision="a" * 40)
        self.assertEqual(result.verdict, "unknown")
        self.assertFalse(result.coverage_complete)
        self.assertIn("workflow snapshot is not a mapping", result.coverage_notes)

class ComputeLifecycleTests(unittest.TestCase):
    def test_non_mapping_workload_snapshot_is_deferred(self):
        plan = plan_compute(None, [])
        self.assertEqual(plan.status, "deferred")
        self.assertEqual(plan.resource_id, "")
        self.assertIn("workload snapshot is not a mapping", plan.reasons)

    def test_plan_uses_only_fresh_explicitly_available_compatible_resource(self):
        workload = {"requirements": {"architecture": "x86_64", "memory_bytes": 8}}
        resources = [
            {"id": "stale", "fresh": False, "available": True,
             "capabilities": {"architecture": "x86_64", "memory_bytes": 64}},
            {"id": "arm", "fresh": True, "available": True,
             "capabilities": {"architecture": "aarch64", "memory_bytes": 64}},
            {"id": "cpu-01", "fresh": True, "available": True,
             "capabilities": {"architecture": "x86_64", "memory_bytes": 64}},
        ]
        plan = plan_compute(workload, resources)
        self.assertEqual(plan.status, "planned")
        self.assertEqual(plan.resource_id, "cpu-01")

    def test_gpu_and_storage_constraints_are_enforced(self):
        workload = {"requirements": {"gpu_count": 2, "storage_bytes": 100,
                                      "accelerators": ["cuda"]}}
        resources = [
            {"id": "small", "fresh": True, "available": True,
             "capabilities": {"gpu_count": 1, "storage_bytes": 500,
                              "accelerators": ["cuda"]}},
            {"id": "fit", "fresh": True, "available": True,
             "capabilities": {"gpu_count": 2, "storage_bytes": 500,
                              "accelerators": ["cuda", "tensor"]}},
        ]
        self.assertEqual(plan_compute(workload, resources).resource_id, "fit")

    def test_cost_and_network_constraints_fail_closed(self):
        workload = {"requirements": {"max_cost": 2.5, "network_mbps": 100}}
        resources = [{"id": "expensive", "fresh": True, "available": True,
                      "capabilities": {"estimated_cost": 3, "network_mbps": 1000}},
                     {"id": "slow", "fresh": True, "available": True,
                      "capabilities": {"estimated_cost": 1, "network_mbps": 10}}]
        self.assertEqual(plan_compute(workload, resources).status, "deferred")

    def test_missing_or_malformed_requirements_are_deferred(self):
        for workload in ({}, {"requirements": None}, {"requirements": []}):
            plan = plan_compute(workload, [
                {"id": "available", "fresh": True, "available": True, "capabilities": {}}
            ])
            self.assertEqual(plan.status, "deferred")
            self.assertEqual(plan.resource_id, "")

    def test_unknown_availability_is_not_available(self):
        plan = plan_compute({"requirements": {}}, [
            {"id": "unknown", "fresh": True, "capabilities": {}}])
        self.assertEqual(plan.status, "deferred")
        self.assertEqual(plan.resource_id, "")

    def test_unknown_requirement_key_defers_instead_of_being_ignored(self):
        plan = plan_compute({"requirements": {"architecture": "x86_64",
                                               "unverified_constraint": "must-hold"}}, [
            {"id": "available", "fresh": True, "available": True,
             "capabilities": {"architecture": "x86_64"}}])
        self.assertEqual(plan.status, "deferred")
        self.assertEqual(plan.resource_id, "")
        self.assertIn("unsupported workload requirement keys", plan.reasons[0])
        self.assertIn("unverified_constraint", plan.reasons[0])

    def test_non_string_requirement_key_defers_deterministically(self):
        plan = plan_compute({"requirements": {7: "unknown"}}, [
            {"id": "available", "fresh": True, "available": True,
             "capabilities": {}}])
        self.assertEqual(plan.status, "deferred")
        self.assertEqual(plan.resource_id, "")
        self.assertIn("unsupported workload requirement keys", plan.reasons[0])

    def test_resource_selection_is_deterministic(self):
        workload = {"requirements": {}}
        resources = [{"id": "z", "fresh": True, "available": True, "capabilities": {}},
                     {"id": "a", "fresh": True, "available": True, "capabilities": {}}]
        self.assertEqual(plan_compute(workload, resources).resource_id, "a")

    def test_non_mapping_inventory_entries_are_deferred_not_crashing(self):
        plan = plan_compute({"requirements": {}}, [
            None, "not-a-resource",
            {"id": "usable", "fresh": True, "available": True, "capabilities": {}},
        ])
        self.assertEqual(plan.status, "planned")
        self.assertEqual(plan.resource_id, "usable")

    def test_malformed_explicit_zero_valued_numeric_requirements_are_rejected(self):
        for invalid in (False, "", "0"):
            plan = plan_compute(
                {"requirements": {"cpu_cores": invalid}},
                [{"id": "candidate", "fresh": True, "available": True,
                  "capabilities": {"cpu_cores": 0}}],
            )
            self.assertEqual(plan.status, "deferred")

    def test_non_finite_numeric_capacity_is_rejected(self):
        for required, capacity in ((float("nan"), 100), (float("inf"), 100),
                                   (10, float("nan")), (10, float("inf"))):
            plan = plan_compute(
                {"requirements": {"cpu_cores": required}},
                [{"id": "candidate", "fresh": True, "available": True,
                  "capabilities": {"cpu_cores": capacity}}],
            )
            self.assertEqual(plan.status, "deferred")

    def test_non_finite_or_negative_cost_evidence_is_rejected(self):
        for maximum, estimate in ((float("nan"), 1), (float("inf"), 1),
                                  (10, float("nan")), (10, float("inf")),
                                  (10, -1)):
            plan = plan_compute(
                {"requirements": {"max_cost": maximum}},
                [{"id": "candidate", "fresh": True, "available": True,
                  "capabilities": {"estimated_cost": estimate}}],
            )
            self.assertEqual(plan.status, "deferred")

    def test_non_string_or_blank_resource_identity_is_rejected(self):
        for resource_id in (None, 7, "   "):
            plan = plan_compute(
                {"requirements": {}},
                [{"id": resource_id, "fresh": True, "available": True,
                  "capabilities": {}}],
            )
            self.assertEqual(plan.status, "deferred")

    def test_arbitrarily_large_integer_constraints_do_not_overflow(self):
        required = 10 ** 1000
        capacity = 10 ** 1001
        plan = plan_compute(
            {"requirements": {"cpu_cores": required, "max_cost": capacity}},
            [{"id": "large-capacity", "fresh": True, "available": True,
              "capabilities": {"cpu_cores": capacity, "estimated_cost": required}}],
        )
        self.assertEqual(plan.status, "planned")
        self.assertEqual(plan.resource_id, "large-capacity")

    def test_non_iterable_inventory_is_deferred(self):
        plan = plan_compute({"requirements": {}}, None)
        self.assertEqual(plan.status, "deferred")
        self.assertEqual(plan.resource_id, "")
        self.assertIn("not iterable", plan.reasons[0])

    def test_recompute_requires_matching_digest_and_verified_prior_result(self):
        inputs = {"source": "abc", "toolchain": "v1"}
        current_digest = digest(inputs)
        good = assess_recompute({"input_digest": current_digest, "verified": True}, inputs)
        self.assertFalse(good.stale)
        self.assertIsNone(good.recompute_plan_digest)
        changed = assess_recompute({"input_digest": current_digest, "verified": True},
                                   {"source": "abc", "toolchain": "v2"})
        self.assertTrue(changed.stale)
        self.assertIsNotNone(changed.recompute_plan_digest)

    def test_malformed_recompute_snapshots_defer_without_raising(self):
        for prior, current in ((None, {"source": "x"}),
                               ({"verified": True}, None),
                               (None, None)):
            result = assess_recompute(prior, current)
            self.assertTrue(result.stale)
            self.assertIn("prior result or current input snapshot is not a mapping",
                          result.reasons)
            self.assertIsNotNone(result.recompute_plan_digest)

    def test_unverified_result_is_stale_even_when_inputs_match(self):
        inputs = {"source": "abc"}
        result = assess_recompute({"input_digest": digest(inputs), "verified": False}, inputs)
        self.assertTrue(result.stale)
        self.assertIn("prior result is not independently verified", result.reasons)



class FailClosedIteratorTests(unittest.TestCase):
    def test_pr_event_inventory_iteration_failure_is_unknown(self):
        def broken_workflows():
            yield {"name": "partial", "on": ["push"], "permissions": "read-all",
                   "jobs": {"check": {"steps": [{"run": "echo safe"}]}}}
            raise RuntimeError("inventory interrupted")

        result = review_pr_event_paths(
            broken_workflows(), source_revision="d" * 40, graph_complete=True
        )
        self.assertEqual(result.verdict, "unknown")
        self.assertFalse(result.coverage_complete)
        self.assertIn("could not be fully iterated", " ".join(result.coverage_notes))

    def test_compute_inventory_iteration_failure_defers_partial_candidates(self):
        def broken_resources():
            yield {"id": "apparently-usable", "fresh": True, "available": True,
                   "capabilities": {}}
            raise RuntimeError("inventory interrupted")

        result = plan_compute({"requirements": {}}, broken_resources())
        self.assertEqual(result.status, "deferred")
        self.assertEqual(result.resource_id, "")
        self.assertIn("could not be fully iterated", result.reasons[0])

if __name__ == "__main__":
    unittest.main()
