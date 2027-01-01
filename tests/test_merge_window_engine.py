"""Offline tests for the checkpoint and merge-window engine."""
import ast
import importlib.util
import pathlib
import unittest

ROOT = pathlib.Path(__file__).parents[1]
MODULE = ROOT / "scripts" / "merge_window_engine.py"
spec = importlib.util.spec_from_file_location("merge_window_engine", MODULE)
engine = importlib.util.module_from_spec(spec)
spec.loader.exec_module(engine)


def checkpoint(**updates):
    value = {
        "schema_version": "1.0", "checkpoint_id": "pre-1",
        "checkpoint_type": "pre_window", "scope": {"repository": "owner/repo"},
        "captured_at": "2026-12-26T18:00:00Z", "source_revision": "git:abc",
        "source_revisions": [{"source_id": "repo", "revision": "abc"}],
        "evidence_refs": [{"evidence_id": "readiness-1", "owner": "#1290", "revision": "r1"}],
        "completeness": "complete",
    }
    value.update(updates)
    return value


def candidate(candidate_id="a", **updates):
    value = {
        "candidate_id": candidate_id, "provider_id": "github",
        "repository_id": "owner/repo", "change_id": "pull/1",
        "head_sha": "1" * 40, "base_sha": "2" * 40,
        "target_ref": "refs/heads/main", "admitted_at": "2026-12-26T18:00:00Z",
        "observed_at": "2026-12-26T18:30:00Z", "evidence_revision": "evidence:r1",
        "checks_status": "success", "review_status": "approved",
        "mergeability": "mergeable", "dependency_status": "satisfied",
        "policy_status": "clear", "milestone_status": "satisfied",
        "milestone_evidence_revision": "milestone-evidence:r1", "depends_on": [],
    }
    value.update(updates)
    return value


def reconciliation_plan():
    plan = {
        "plan_id": "p-reconcile",
        "checkpoint_digest": "sha256:" + "b" * 64,
        "admitted_candidate_ids": ["a"],
        "candidate_evaluations": [{
            "candidate_id": "a", "identity": {
                "provider_id": "github", "repository_id": "owner/repo", "change_id": "pull/1",
                "head_sha": "1" * 40, "base_sha": "2" * 40,
                "target_ref": "refs/heads/main"
            }
        }]
    }
    plan["plan_digest"] = engine.digest(plan)
    return plan


def post_window_checkpoint(**updates):
    value = checkpoint(checkpoint_type="post_window", checkpoint_id="post-1")
    value.update(updates)
    return engine.capture_checkpoint(value)


def observation(**updates):
    value = {
        "candidate_id": "a", "provider_id": "github", "repository_id": "owner/repo",
        "change_id": "pull/1", "candidate_head_sha": "1" * 40,
        "base_sha": "2" * 40, "target_ref": "refs/heads/main",
        "independently_verified": True,
    }
    value.update(updates)
    return value

def request(candidates=None, **window_updates):
    window = {
        "window_id": "w1", "admission_cutoff": "2026-12-26T20:00:00Z", "capacity": 5,
        "start_condition": "all candidates revalidated", "end_condition": "all candidates reconciled",
        "stop_conditions": ["required check regression"],
        "milestone_refs": [{"milestone_id": "milestone-1", "milestone_revision": "m1", "criteria_revision": "c1"}],
    }
    window.update(window_updates)
    return {
        "plan_id": "p1", "policy": {"version": "1.0", "max_evidence_age_seconds": 3600},
        "window": window, "checkpoint": {"checkpoint_digest": "sha256:" + "a" * 64},
        "source_revision": "git:abc", "evaluation_time": "2026-12-26T19:00:00Z",
        "candidates": candidates if candidates is not None else [candidate()],
    }


class CheckpointTests(unittest.TestCase):
    def test_capture_is_deterministic_and_immutable(self):
        first = engine.capture_checkpoint(checkpoint())
        second = engine.capture_checkpoint(checkpoint())
        self.assertEqual(first["checkpoint_digest"], second["checkpoint_digest"])
        self.assertTrue(first["read_only"])

    def test_captured_checkpoint_can_be_revalidated_without_digest_drift(self):
        captured = engine.capture_checkpoint(checkpoint())
        verified = engine.capture_checkpoint(captured)
        self.assertEqual(captured["checkpoint_digest"], verified["checkpoint_digest"])

    def test_checkpoint_requires_evidence_provenance(self):
        with self.assertRaisesRegex(ValueError, "non-empty array"):
            engine.capture_checkpoint(checkpoint(evidence_refs=[]))

    def test_partial_checkpoint_fails_closed(self):
        with self.assertRaisesRegex(ValueError, "incomplete"):
            engine.capture_checkpoint(checkpoint(completeness="partial"))

    def test_unknown_checkpoint_type_rejected(self):
        with self.assertRaises(ValueError):
            engine.capture_checkpoint(checkpoint(checkpoint_type="other"))

    def test_digest_mismatch_rejected(self):
        with self.assertRaisesRegex(ValueError, "digest mismatch"):
            engine.capture_checkpoint(checkpoint(checkpoint_digest="sha256:" + "0" * 64))

    def test_timezone_required(self):
        with self.assertRaises(ValueError):
            engine.capture_checkpoint(checkpoint(captured_at="2026-12-26T18:00:00"))


    def test_checkpoint_rejects_unknown_root_property(self):
        with self.assertRaisesRegex(ValueError, "unsupported properties"):
            engine.capture_checkpoint(checkpoint(unrecognized=True))

    def test_checkpoint_rejects_unknown_nested_properties(self):
        for updates in (
            {"source_revisions": [{"source_id": "repo", "revision": "abc", "unexpected": "x"}]},
            {"evidence_refs": [{"evidence_id": "e1", "owner": "#1290", "revision": "r1", "unexpected": "x"}]},
        ):
            with self.subTest(updates=updates):
                with self.assertRaisesRegex(ValueError, "unsupported properties"):
                    engine.capture_checkpoint(checkpoint(**updates))

    def test_checkpoint_enforces_identifier_length(self):
        with self.assertRaisesRegex(ValueError, "1 to 200"):
            engine.capture_checkpoint(checkpoint(checkpoint_id="x" * 201))

    def test_checkpoint_enforces_rfc3339_timestamps_at_all_schema_paths(self):
        for updates in (
            {"captured_at": "2026-12-26"},
            {"source_revisions": [{"source_id": "repo", "revision": "abc", "observed_at": "2026-12-26T18:00:00"}]},
        ):
            with self.subTest(updates=updates):
                with self.assertRaisesRegex(ValueError, "RFC 3339"):
                    engine.capture_checkpoint(checkpoint(**updates))

    def test_checkpoint_validates_optional_schema_properties(self):
        invalid_updates = (
            {"checkpoint_digest": "sha256:NOT-LOWERCASE"},
            {"engine_version": 7},
            {"read_only": False},
            {"evidence_refs": [{"evidence_id": "e1", "owner": "#1290", "revision": "r1", "digest": "bad"}]},
        )
        for updates in invalid_updates:
            with self.subTest(updates=updates):
                with self.assertRaises(ValueError):
                    engine.capture_checkpoint(checkpoint(**updates))

    def test_checkpoint_accepts_valid_optional_schema_properties(self):
        captured = engine.capture_checkpoint(checkpoint(
            source_revisions=[{"source_id": "repo", "revision": "abc", "observed_at": "2026-12-26T18:00:00Z"}],
            evidence_refs=[{"evidence_id": "e1", "owner": "#1290", "revision": "r1", "digest": "sha256:" + "a" * 64}],
        ))
        self.assertTrue(captured["read_only"])
        self.assertEqual(len(captured["checkpoint_digest"]), 71)


class PlanningTests(unittest.TestCase):
    def test_plan_is_deterministic_and_advisory(self):
        one = engine.plan_window(request())
        two = engine.plan_window(request())
        self.assertEqual(one, two)
        self.assertEqual(one["admitted_candidate_ids"], ["a"])
        self.assertFalse(one["authorization_granted"])
        self.assertFalse(one["merge_execution_enabled"])
        self.assertFalse(one["dispatch_enabled"])

    def test_exact_head_and_base_are_bound(self):
        result = engine.plan_window(request())
        identity = result["candidate_evaluations"][0]["identity"]
        self.assertEqual(identity["head_sha"], "1" * 40)
        self.assertEqual(identity["base_sha"], "2" * 40)

    def test_plan_digest_binds_evidence_observation_revision(self):
        first = engine.plan_window(request())
        changed = engine.plan_window(request([candidate(observed_at="2026-12-26T18:31:00Z")]))
        self.assertNotEqual(first["plan_digest"], changed["plan_digest"])
        self.assertNotEqual(
            first["candidate_evaluations"][0]["identity"]["evidence_digest"],
            changed["candidate_evaluations"][0]["identity"]["evidence_digest"],
        )

    def test_missing_evidence_is_unknown(self):
        item = candidate()
        item.pop("base_sha")
        result = engine.plan_window(request([item]))
        self.assertEqual(result["candidate_evaluations"][0]["status"], "unknown")

    def test_stale_evidence_fails_closed(self):
        result = engine.plan_window(request([candidate(observed_at="2026-12-26T10:00:00Z")]))
        self.assertEqual(result["candidate_evaluations"][0]["status"], "stale")

    def test_future_evidence_fails_closed(self):
        result = engine.plan_window(request([candidate(observed_at="2026-12-26T21:00:00Z")]))
        self.assertEqual(result["candidate_evaluations"][0]["status"], "stale")

    def test_after_cutoff_is_deferred(self):
        result = engine.plan_window(request([candidate(admitted_at="2026-12-26T20:01:00Z")]))
        self.assertEqual(result["candidate_evaluations"][0]["status"], "deferred")

    def test_failed_checks_block(self):
        result = engine.plan_window(request([candidate(checks_status="failure")]))
        self.assertEqual(result["candidate_evaluations"][0]["status"], "blocked")

    def test_review_not_approved_blocks(self):
        result = engine.plan_window(request([candidate(review_status="pending")]))
        self.assertEqual(result["candidate_evaluations"][0]["status"], "blocked")

    def test_unknown_mergeability_blocks(self):
        result = engine.plan_window(request([candidate(mergeability="unknown")]))
        self.assertEqual(result["candidate_evaluations"][0]["status"], "blocked")

    def test_milestone_conditional_is_not_fully_eligible(self):
        result = engine.plan_window(request([candidate(milestone_status="conditional")]))
        self.assertEqual(result["candidate_evaluations"][0]["status"], "conditionally_eligible")

    def test_capacity_defers_overflow(self):
        result = engine.plan_window(request([candidate("a"), candidate("b")], capacity=1))
        statuses = {x["candidate_id"]: x["status"] for x in result["candidate_evaluations"]}
        self.assertEqual(statuses, {"a": "eligible", "b": "deferred"})

    def test_dependency_order_is_deterministic(self):
        a = candidate("a")
        b = candidate("b", depends_on=["a"])
        result = engine.plan_window(request([b, a]))
        self.assertEqual(result["dependency_order"], ["a", "b"])

    def test_missing_dependency_blocks_candidate(self):
        result = engine.plan_window(request([candidate("b", depends_on=["missing"])]))
        self.assertEqual(result["candidate_evaluations"][0]["status"], "blocked")

    def test_dependency_cycle_blocks(self):
        a = candidate("a", depends_on=["b"])
        b = candidate("b", depends_on=["a"])
        result = engine.plan_window(request([a, b]))
        self.assertTrue(all(x["status"] == "blocked" for x in result["candidate_evaluations"]))

    def test_dependency_on_blocked_candidate_blocks_dependent(self):
        a = candidate("a", checks_status="failure")
        b = candidate("b", depends_on=["a"])
        result = engine.plan_window(request([a, b]))
        statuses = {x["candidate_id"]: x["status"] for x in result["candidate_evaluations"]}
        self.assertEqual(statuses, {"a": "blocked", "b": "blocked"})

    def test_duplicate_candidate_rejected(self):
        with self.assertRaisesRegex(ValueError, "unique"):
            engine.plan_window(request([candidate("a"), candidate("a")]))

    def test_invalid_capacity_rejected(self):
        with self.assertRaises(ValueError):
            engine.plan_window(request(capacity=-1))

    def test_window_requires_canonical_milestone_reference(self):
        with self.assertRaisesRegex(ValueError, "canonical milestone"):
            engine.plan_window(request(milestone_refs=[]))

    def test_missing_milestone_evidence_fails_closed(self):
        item = candidate()
        item.pop("milestone_evidence_revision")
        result = engine.plan_window(request([item]))
        self.assertEqual(result["candidate_evaluations"][0]["status"], "unknown")


class LifecycleAndReconciliationTests(unittest.TestCase):
    def test_valid_transition(self):
        event = engine.transition_window("planned", "ready")
        self.assertEqual(event["to_state"], "ready")

    def test_invalid_transition_rejected(self):
        with self.assertRaises(ValueError):
            engine.transition_window("closed", "open")

    def test_block_requires_reason(self):
        with self.assertRaisesRegex(ValueError, "reason"):
            engine.transition_window("open", "blocked")

    def test_reconciliation_requires_independent_verification(self):
        plan = reconciliation_plan()
        report = engine.reconcile_window(
            plan, post_window_checkpoint(),
            [observation(merge_observed=True, independently_verified=False,
                         resulting_head_sha="d" * 40)]
        )
        self.assertEqual(report["candidate_results"][0]["status"], "ambiguous")
        self.assertFalse(report["milestone_completion_asserted"])

    def test_missing_reconciliation_observation_is_ambiguous(self):
        report = engine.reconcile_window(reconciliation_plan(), post_window_checkpoint(), [])
        self.assertEqual(report["candidate_results"][0]["status"], "ambiguous")

    def test_verified_external_merge_observation_is_reported_not_performed(self):
        report = engine.reconcile_window(
            reconciliation_plan(), post_window_checkpoint(),
            [observation(merge_observed=True, resulting_head_sha="d" * 40)]
        )
        self.assertEqual(report["candidate_results"][0]["status"], "merged_verified")
        self.assertFalse(report["merge_execution_enabled"])
        self.assertEqual(report["post_checkpoint_digest"], post_window_checkpoint()["checkpoint_digest"])

    def test_reconciliation_reports_partial_application_with_exact_identity(self):
        report = engine.reconcile_window(
            reconciliation_plan(), post_window_checkpoint(),
            [observation(partial_application=True)]
        )
        self.assertEqual(report["candidate_results"][0]["status"], "partially_applied")

    def test_reconciliation_reports_verified_failure_with_exact_identity(self):
        report = engine.reconcile_window(
            reconciliation_plan(), post_window_checkpoint(),
            [observation(failed=True)]
        )
        self.assertEqual(report["candidate_results"][0]["status"], "failed")

    def test_reconciliation_reports_external_change_only_after_identity_verification(self):
        report = engine.reconcile_window(
            reconciliation_plan(), post_window_checkpoint(),
            [observation(external_change=True)]
        )
        self.assertEqual(report["candidate_results"][0]["status"], "externally_changed")

    def test_reconciliation_reports_unverifiable_outcome_only_after_identity_verification(self):
        report = engine.reconcile_window(
            reconciliation_plan(), post_window_checkpoint(),
            [observation(unverifiable=True)]
        )
        self.assertEqual(report["candidate_results"][0]["status"], "unverifiable")

    def test_verified_not_merged_observation_requires_exact_identity(self):
        report = engine.reconcile_window(
            reconciliation_plan(), post_window_checkpoint(),
            [observation(merge_observed=False)]
        )
        self.assertEqual(report["candidate_results"][0]["status"], "not_merged_verified")

    def test_identity_mismatch_fails_closed_for_every_outcome_class_and_identity_field(self):
        outcomes = (
            {"merge_observed": True, "resulting_head_sha": "d" * 40},
            {"partial_application": True}, {"failed": True},
            {"merge_observed": False}, {"external_change": True}, {"unverifiable": True},
        )
        mismatches = {
            "provider_id": "gitlab", "repository_id": "other/repo", "change_id": "merge_request/2",
            "candidate_head_sha": "e" * 40, "base_sha": "f" * 40, "target_ref": "refs/heads/release",
        }
        for field, wrong_value in mismatches.items():
            for outcome in outcomes:
                with self.subTest(field=field, outcome=outcome):
                    report = engine.reconcile_window(
                        reconciliation_plan(), post_window_checkpoint(),
                        [observation(**{field: wrong_value}, **outcome)]
                    )
                    self.assertEqual(report["candidate_results"][0]["status"], "ambiguous")
                    self.assertIn("identity", report["candidate_results"][0]["reasons"][0])

    def test_contradictory_outcome_flags_fail_closed(self):
        report = engine.reconcile_window(
            reconciliation_plan(), post_window_checkpoint(),
            [observation(merge_observed=True, partial_application=True, resulting_head_sha="d" * 40)]
        )
        self.assertEqual(report["candidate_results"][0]["status"], "ambiguous")
        self.assertIn("contradictory", report["candidate_results"][0]["reasons"][0])

    def test_missing_identity_fails_closed(self):
        item = observation(partial_application=True)
        item.pop("change_id")
        report = engine.reconcile_window(reconciliation_plan(), post_window_checkpoint(), [item])
        self.assertEqual(report["candidate_results"][0]["status"], "ambiguous")

    def test_duplicate_reconciliation_observation_rejected(self):
        with self.assertRaisesRegex(ValueError, "duplicate"):
            engine.reconcile_window(
                reconciliation_plan(), post_window_checkpoint(),
                [observation(), observation()]
            )

    def test_tampered_plan_rejected_during_reconciliation(self):
        plan = reconciliation_plan()
        plan["admitted_candidate_ids"] = []
        with self.assertRaisesRegex(ValueError, "digest mismatch"):
            engine.reconcile_window(plan, post_window_checkpoint(), [])

    def test_post_checkpoint_requires_complete_post_window_snapshot(self):
        with self.assertRaisesRegex(ValueError, "post-window checkpoint"):
            engine.reconcile_window(reconciliation_plan(), {"checkpoint_digest": "sha256:" + "c" * 64}, [])

    def test_post_checkpoint_rejects_malformed_digest(self):
        post = post_window_checkpoint()
        post["checkpoint_digest"] = "sha256:not-a-digest"
        with self.assertRaisesRegex(ValueError, "valid sha256"):
            engine.reconcile_window(reconciliation_plan(), post, [])

    def test_post_checkpoint_rejects_digest_tampering(self):
        post = post_window_checkpoint()
        post["scope"] = {"repository": "attacker/changed"}
        with self.assertRaisesRegex(ValueError, "digest mismatch"):
            engine.reconcile_window(reconciliation_plan(), post, [])

    def test_post_checkpoint_must_be_post_window_type(self):
        wrong_type = engine.capture_checkpoint(checkpoint(checkpoint_type="pre_window"))
        with self.assertRaisesRegex(ValueError, "checkpoint_type post_window"):
            engine.reconcile_window(reconciliation_plan(), wrong_type, [])

    def test_resulting_head_must_be_a_git_object_id(self):
        report = engine.reconcile_window(
            reconciliation_plan(), post_window_checkpoint(),
            [observation(merge_observed=True, resulting_head_sha="not-a-sha")]
        )
        self.assertEqual(report["candidate_results"][0]["status"], "ambiguous")

class SideEffectBoundaryTests(unittest.TestCase):
    def test_engine_has_no_network_or_mutation_imports(self):
        tree = ast.parse(MODULE.read_text(encoding="utf-8"))
        imports = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                imports.update(alias.name.split(".")[0] for alias in node.names)
            elif isinstance(node, ast.ImportFrom) and node.module:
                imports.add(node.module.split(".")[0])
        forbidden = {"socket", "requests", "urllib", "http", "subprocess", "git", "github", "gitlab"}
        self.assertFalse(imports & forbidden)
        source = MODULE.read_text(encoding="utf-8").lower()
        for forbidden_call in ("merge_pull_request(", "enable_auto_merge(", "dispatch_workflow(", "update_ref(", "create_branch("):
            self.assertNotIn(forbidden_call, source)
        self.assertIn('"authorization_granted": false', source)
        self.assertIn('"merge_execution_enabled": false', source)
        self.assertIn('"dispatch_enabled": false', source)


if __name__ == "__main__":
    unittest.main()
