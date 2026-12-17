"""Offline regression tests for the tranche sub-capability."""
import copy
import hashlib
import json
import unittest

from scripts.advanced_work_orchestration_tranche import (
    TrancheError, partition_work_items, qualify_work_items, reconcile_tranche,
    seal_drift_reasons, seal_tranche, validate_seal, validate_work_items,
)

REV_A = hashlib.sha256(b"revision-a").hexdigest()
REV_B = hashlib.sha256(b"revision-b").hexdigest()
EVIDENCE_A = hashlib.sha256(b"evidence-a").hexdigest()
EVIDENCE_B = hashlib.sha256(b"evidence-b").hexdigest()
PLAN = hashlib.sha256(b"plan-v1").hexdigest()
LIMITS = {"max_items": 2, "max_cost_units": 5}


def item(item_id, revision=REV_A, deps=None, cost=2, priority=0):
    return {
        "item_id": item_id, "source_revision": revision, "scope": "repo",
        "depends_on": deps or [], "priority": priority, "cost_units": cost,
    }


class TrancheContractTests(unittest.TestCase):
    def setUp(self):
        self.items = [item("a"), item("b", deps=["a"]), item("c", REV_B)]

    def test_partition_is_byte_deterministic_and_bounded(self):
        first = partition_work_items(self.items, LIMITS)
        second = partition_work_items(list(reversed(self.items)), LIMITS)
        self.assertEqual(first, second)
        self.assertTrue(all(len(t["item_ids"]) <= 2 for t in first["tranches"]))
        self.assertTrue(all(t["cost_units"] <= 5 for t in first["tranches"]))
        self.assertLess(
            first["tranches"].index(next(t for t in first["tranches"] if "a" in t["item_ids"])),
            first["tranches"].index(next(t for t in first["tranches"] if "b" in t["item_ids"])),
        )

    def test_work_item_identity_scope_and_dependency_bounds_are_strict(self):
        invalid_items = [
            [item(" padded ")],
            [item("a", deps=["   "])],
            [item("a", deps=["x" * 129])],
            [dict(item("a"), scope="x" * 257)],
            [dict(item("a"), scope=" repo ")],
        ]
        for candidate in invalid_items:
            with self.subTest(candidate=candidate):
                with self.assertRaises(TrancheError):
                    validate_work_items(candidate)

    def test_dependency_cycle_and_missing_dependency_fail_closed(self):
        with self.assertRaisesRegex(TrancheError, "cycle"):
            partition_work_items([item("a", deps=["b"]), item("b", deps=["a"])], LIMITS)
        with self.assertRaisesRegex(TrancheError, "missing dependencies"):
            partition_work_items([item("a", deps=["missing"])], LIMITS)

    def test_limits_reject_boolean_and_oversize_item(self):
        with self.assertRaises(TrancheError):
            partition_work_items(self.items, {"max_items": True, "max_cost_units": 5})
        with self.assertRaisesRegex(TrancheError, "exceeds max_cost_units"):
            partition_work_items([item("large", cost=6)], LIMITS)

    def test_qualification_requires_revision_bound_evidence_and_scope(self):
        evidence = {
            "a": {"source_revision": REV_A, "eligible": True, "evidence_digest": EVIDENCE_A},
            "b": {"source_revision": REV_B, "eligible": True, "evidence_digest": EVIDENCE_B},
            "c": {"source_revision": REV_B, "eligible": True, "evidence_digest": EVIDENCE_B},
        }
        report = qualify_work_items(self.items, evidence, allowed_scopes=["repo"])
        self.assertEqual(report["blocked_item_ids"], ["b"])
        self.assertIn("evidence_revision_mismatch", report["results"][1]["reasons"])
        report = qualify_work_items(self.items, evidence, allowed_scopes=["other"])
        self.assertEqual(len(report["blocked_item_ids"]), 3)

    def test_missing_and_malformed_evidence_never_qualifies(self):
        report = qualify_work_items(self.items, {}, allowed_scopes=["repo"])
        self.assertEqual(report["eligible_item_ids"], [])
        bad = {"a": {"source_revision": REV_A, "eligible": True, "evidence_digest": "bad"}}
        report = qualify_work_items([self.items[0]], bad, allowed_scopes=["repo"])
        self.assertIn("evidence_digest_invalid", report["results"][0]["reasons"])

    def test_seal_digest_and_drift_invalidation(self):
        manifest = seal_tranche("tranche-0001", self.items[:2], LIMITS, plan_digest=PLAN)
        self.assertTrue(validate_seal(manifest))
        self.assertEqual(seal_drift_reasons(manifest, self.items[:2], LIMITS, current_plan_digest=PLAN), [])
        changed = [self.items[0], item("b", REV_B, deps=["a"])]
        self.assertIn("membership_or_source_revision_drift", seal_drift_reasons(
            manifest, changed, LIMITS, current_plan_digest=PLAN
        ))
        self.assertIn("plan_drift", seal_drift_reasons(
            manifest, self.items[:2], LIMITS, current_plan_digest=EVIDENCE_A
        ))
        tampered = copy.deepcopy(manifest)
        tampered["members"][0]["item_id"] = "tampered"
        self.assertFalse(validate_seal(tampered))

    def test_seal_supports_dependency_from_an_earlier_tranche(self):
        dependent_only = [item("later", deps=["earlier"])]
        with self.assertRaisesRegex(TrancheError, "dependency_snapshots"):
            seal_tranche("tranche-0002", dependent_only, LIMITS, plan_digest=PLAN)
        manifest = seal_tranche(
            "tranche-0002", dependent_only, LIMITS, plan_digest=PLAN,
            dependency_snapshots={"earlier": REV_A},
        )
        self.assertTrue(validate_seal(manifest))
        self.assertEqual(manifest["members"][0]["depends_on"], ["earlier"])
        self.assertEqual(manifest["external_dependencies"][0]["source_revision"], REV_A)
        drift = seal_drift_reasons(
            manifest, dependent_only, LIMITS, current_plan_digest=PLAN,
            current_dependency_snapshots={"earlier": REV_B},
        )
        self.assertIn("membership_or_source_revision_drift", drift)

    def test_invalid_prerequisite_digest_blocks_dependent(self):
        evidence = {
            "a": {"source_revision": REV_A, "eligible": True, "evidence_digest": "invalid"},
            "b": {"source_revision": REV_A, "eligible": True, "evidence_digest": EVIDENCE_B},
        }
        report = qualify_work_items(
            [item("a"), item("b", deps=["a"])], evidence, allowed_scopes=["repo"]
        )
        self.assertEqual(report["eligible_item_ids"], [])
        self.assertIn("dependency_not_qualified:a", report["results"][1]["reasons"])

    def test_seal_rejects_effect_authority_and_over_limit(self):
        manifest = seal_tranche("tranche-0001", self.items[:2], LIMITS, plan_digest=PLAN)
        manifest["effects"]["dispatch"] = True
        self.assertFalse(validate_seal(manifest))
        with self.assertRaises(TrancheError):
            seal_tranche("too-large", self.items, {"max_items": 2, "max_cost_units": 3}, plan_digest=PLAN)

    def test_seal_rejects_unknown_effects_and_malformed_members_even_with_recomputed_digests(self):
        manifest = seal_tranche("tranche-0001", self.items[:2], LIMITS, plan_digest=PLAN)

        def reseal(value):
            value["manifest_digest"] = hashlib.sha256(json.dumps(
                {key: item for key, item in value.items() if key != "manifest_digest"},
                ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False,
            ).encode("utf-8")).hexdigest()

        unknown_effect = copy.deepcopy(manifest)
        unknown_effect["effects"]["delete"] = True
        reseal(unknown_effect)
        self.assertFalse(validate_seal(unknown_effect))

        malformed_member = copy.deepcopy(manifest)
        malformed_member["members"][0] = {}
        malformed_member["membership_digest"] = hashlib.sha256(json.dumps(
            {"members": malformed_member["members"],
             "external_dependencies": malformed_member["external_dependencies"]},
            ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False,
        ).encode("utf-8")).hexdigest()
        reseal(malformed_member)
        self.assertFalse(validate_seal(malformed_member))

    def test_reconciliation_preserves_partial_and_unknown_states(self):
        manifest = seal_tranche("tranche-0001", self.items[:2], LIMITS, plan_digest=PLAN)
        events = [
            {"event_id": "e1", "item_id": "a", "source_revision": REV_A, "state": "completed", "sequence": 1},
            {"event_id": "e2", "item_id": "b", "source_revision": REV_A, "state": "running", "sequence": 2},
        ]
        result = reconcile_tranche(manifest, events)
        self.assertEqual(result["aggregate_state"], "partial")
        self.assertFalse(result["execution_performed"])
        self.assertEqual(result["items"][1]["state"], "running")

    def test_duplicate_conflict_stale_and_unknown_items_block_aggregate(self):
        manifest = seal_tranche("tranche-0001", self.items[:2], LIMITS, plan_digest=PLAN)
        events = [
            {"event_id": "same", "item_id": "a", "source_revision": REV_A, "state": "completed", "sequence": 1},
            {"event_id": "same", "item_id": "a", "source_revision": REV_A, "state": "failed", "sequence": 1},
            {"event_id": "stale", "item_id": "b", "source_revision": REV_B, "state": "completed", "sequence": 3},
            {"event_id": "other", "item_id": "missing", "source_revision": REV_A, "state": "completed", "sequence": 1},
        ]
        result = reconcile_tranche(manifest, events)
        self.assertEqual(result["aggregate_state"], "blocked_or_ambiguous")
        self.assertTrue(any("duplicate_event_conflict" in e for e in result["errors"]))
        self.assertTrue(any("stale_event" in e for e in result["errors"]))
        self.assertTrue(any("unknown_item" in e for e in result["errors"]))

    def test_fixture_and_schema_are_valid_json_contract_inputs(self):
        from pathlib import Path
        root = Path(__file__).resolve().parents[1]
        fixture = json.loads((root / "tests/fixtures/advanced-work-orchestration-tranche.json").read_text())
        schema = json.loads((root / "schema/advanced-work-orchestration-tranche.schema.json").read_text())
        self.assertEqual(fixture["schema_version"], "1.0")
        self.assertEqual(len(fixture["work_items"]), 3)
        self.assertIn("sealedManifest", schema["$defs"])

    def test_unsequenced_stale_event_followed_by_valid_event_fails_closed(self):
        manifest = seal_tranche("tranche-0001", self.items[:1], LIMITS, plan_digest=PLAN)
        events = [
            {"event_id": "stale", "item_id": "a", "source_revision": REV_B, "state": "completed", "sequence": 1},
            {"event_id": "later", "item_id": "a", "source_revision": REV_A, "state": "completed", "sequence": 2},
        ]
        result = reconcile_tranche(manifest, events)
        self.assertEqual(result["aggregate_state"], "blocked_or_ambiguous")
        self.assertIn("stale_event:a", result["errors"])
        self.assertIn("ambiguous_prior_event:a", result["errors"])
        self.assertEqual(result["items"][0]["state"], "unknown")

    def test_out_of_order_events_are_reported_not_silently_reordered(self):
        manifest = seal_tranche("tranche-0001", self.items[:1], LIMITS, plan_digest=PLAN)
        events = [
            {"event_id": "new", "item_id": "a", "source_revision": REV_A, "state": "completed", "sequence": 2},
            {"event_id": "old", "item_id": "a", "source_revision": REV_A, "state": "running", "sequence": 1},
        ]
        result = reconcile_tranche(manifest, events)
        self.assertIn("out_of_order_event:a", result["errors"])
        self.assertEqual(result["aggregate_state"], "blocked_or_ambiguous")


    def test_seal_rejects_unresolved_dependencies_order_and_bound_drift(self):
        manifest = seal_tranche(
            "tranche-0002", [item("later", deps=["earlier"])], LIMITS,
            plan_digest=PLAN, dependency_snapshots={"earlier": REV_A},
        )

        def reseal(value):
            value["membership_digest"] = hashlib.sha256(json.dumps(
                {"members": value["members"],
                 "external_dependencies": value["external_dependencies"]},
                ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False,
            ).encode("utf-8")).hexdigest()
            value["manifest_digest"] = hashlib.sha256(json.dumps(
                {key: item for key, item in value.items() if key != "manifest_digest"},
                ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False,
            ).encode("utf-8")).hexdigest()

        missing_external = copy.deepcopy(manifest)
        missing_external["external_dependencies"] = []
        reseal(missing_external)
        self.assertFalse(validate_seal(missing_external))

        changed_algorithm = copy.deepcopy(manifest)
        changed_algorithm["algorithm_version"] = "unknown-algorithm"
        reseal(changed_algorithm)
        self.assertFalse(validate_seal(changed_algorithm))

        bounded = seal_tranche("tranche-0001", self.items[:2], LIMITS, plan_digest=PLAN)
        bounded["limits"]["max_items"] = 1
        reseal(bounded)
        self.assertFalse(validate_seal(bounded))

        ordered = seal_tranche("tranche-0001", self.items[:2], LIMITS, plan_digest=PLAN)
        ordered["members"].reverse()
        reseal(ordered)
        self.assertFalse(validate_seal(ordered))


if __name__ == "__main__":
    unittest.main()
