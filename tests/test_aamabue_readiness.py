"""Adversarial tests for the read-only AAMABUE readiness evaluator."""
import importlib.util
from pathlib import Path
import unittest

MODULE = Path(__file__).resolve().parents[1] / "scripts" / "aamabue_readiness.py"
SPEC = importlib.util.spec_from_file_location("aamabue_readiness", MODULE)
engine = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(engine)

HEAD = "a" * 40
BASE = "b" * 40


def snapshot(**updates):
    item = {
        "schema_version": "1",
        "operation_id": "op-001",
        "repository": "owner/repo",
        "request_id": "42",
        "event_type": "branch_updated",
        "source_ref": "feature",
        "target_ref": "main",
        "update_completed": True,
        "expected_head_sha": HEAD,
        "observed_head_sha": HEAD,
        "expected_base_sha": BASE,
        "observed_base_sha": BASE,
        "checks_discovery_complete": True,
        "required_check_names": ["unit", "lint"],
        "required_checks": [
            {"name": "unit", "conclusion": "success", "head_sha": HEAD, "base_sha": BASE},
            {"name": "lint", "conclusion": "success", "head_sha": HEAD, "base_sha": BASE},
        ],
        "protection_state_known": True,
        "rulesets_state_known": True,
        "required_reviews_satisfied": True,
        "codeowners_satisfied": True,
        "mergeability_known": True,
        "mergeable": True,
        "is_open": True,
        "is_draft": False,
    }
    item.update(updates)
    return item


class ReadinessTests(unittest.TestCase):
    def test_all_exact_revision_gates_yield_dry_run_only(self):
        result = engine.evaluate(snapshot())
        self.assertEqual(result["decision"], "dry_run_eligible")
        self.assertTrue(result["eligible_for_dry_run"])
        self.assertFalse(result["eligible_for_live_merge"])
        self.assertFalse(result["write_capability"])
        self.assertFalse(result["merge_performed"])

    def test_head_sha_mismatch_is_stale(self):
        result = engine.evaluate(snapshot(observed_head_sha="c" * 40))
        self.assertEqual(result["decision"], "stale")

    def test_base_sha_mismatch_is_stale(self):
        result = engine.evaluate(snapshot(observed_base_sha="d" * 40))
        self.assertEqual(result["decision"], "stale")

    def test_check_evidence_for_old_head_is_stale(self):
        checks = snapshot()["required_checks"]
        checks[0]["head_sha"] = "c" * 40
        self.assertEqual(engine.evaluate(snapshot(required_checks=checks))["decision"], "stale")

    def test_check_evidence_for_old_base_is_stale(self):
        checks = snapshot()["required_checks"]
        checks[0]["base_sha"] = "c" * 40
        self.assertEqual(engine.evaluate(snapshot(required_checks=checks))["decision"], "stale")

    def test_every_non_success_required_conclusion_blocks(self):
        for conclusion in ("pending", "queued", "in_progress", "failure", "cancelled",
                           "timed_out", "neutral", "skipped", "action_required"):
            with self.subTest(conclusion=conclusion):
                checks = snapshot()["required_checks"]
                checks[0]["conclusion"] = conclusion
                result = engine.evaluate(snapshot(required_checks=checks))
                self.assertEqual(result["decision"], "blocked")

    def test_unknown_conclusion_is_unknown_not_green(self):
        checks = snapshot()["required_checks"]
        checks[0]["conclusion"] = "future-state"
        self.assertEqual(engine.evaluate(snapshot(required_checks=checks))["decision"], "unknown")

    def test_missing_duplicate_or_incomplete_check_evidence_is_unknown(self):
        for changes in (
            {"required_checks": []},
            {"required_checks": snapshot()["required_checks"] + [snapshot()["required_checks"][0]]},
            {"checks_discovery_complete": False},
        ):
            with self.subTest(changes=changes):
                self.assertEqual(engine.evaluate(snapshot(**changes))["decision"], "unknown")

    def test_unknown_protection_or_rulesets_blocks_as_unknown(self):
        for field in ("protection_state_known", "rulesets_state_known"):
            self.assertEqual(engine.evaluate(snapshot(**{field: None}))["decision"], "unknown")

    def test_unsatisfied_reviews_and_codeowners_block(self):
        for field in ("required_reviews_satisfied", "codeowners_satisfied"):
            result = engine.evaluate(snapshot(**{field: False}))
            self.assertEqual(result["decision"], "blocked")

    def test_unknown_mergeability_is_unknown(self):
        self.assertEqual(engine.evaluate(snapshot(mergeability_known=False))["decision"], "unknown")

    def test_conflict_draft_or_closed_request_blocks(self):
        for changes in ({"mergeable": False}, {"is_draft": True}, {"is_open": False}):
            with self.subTest(changes=changes):
                self.assertEqual(engine.evaluate(snapshot(**changes))["decision"], "blocked")

    def test_branch_update_must_be_verified(self):
        self.assertEqual(engine.evaluate(snapshot(update_completed=False))["decision"], "unknown")

    def test_staleness_takes_precedence_over_blockers(self):
        result = engine.evaluate(snapshot(observed_head_sha="c" * 40, is_draft=True))
        self.assertEqual(result["decision"], "stale")

    def test_invalid_schema_version_is_unknown(self):
        self.assertEqual(engine.evaluate(snapshot(schema_version="99"))["decision"], "unknown")

    def test_invalid_input_type_rejected(self):
        with self.assertRaises(ValueError):
            engine.evaluate([])


if __name__ == "__main__":
    unittest.main()
