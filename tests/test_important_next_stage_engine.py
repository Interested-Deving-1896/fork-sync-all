import importlib.util
import unittest
from pathlib import Path

MODULE_PATH = Path(__file__).resolve().parents[1] / "scripts" / "important-next-stage-engine.py"
SPEC = importlib.util.spec_from_file_location("important_next_stage_engine", MODULE_PATH)
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)
evaluate = MODULE.evaluate


def stage(sid, priority, deps=None, **extra):
    value = {"id": sid, "title": sid.replace("_", " ").title(), "status": "pending",
             "priority": priority, "depends_on": deps or [], "risk": "low",
             "evidence_refs": ["sha256:abc"]}
    value.update(extra)
    return value


class ImportantNextStageTests(unittest.TestCase):
    def test_selects_highest_priority_dependency_ready_stage(self):
        payload = {"operation_id": "op-1", "stages": [
            stage("blocked", 100, ["later"]),
            {"id": "later", "title": "Later", "status": "completed", "priority": 10,
             "depends_on": [], "risk": "low", "evidence_refs": ["receipt:1"]},
            stage("best", 80), stage("other", 40)
        ]}
        result = evaluate(payload)
        self.assertEqual(result["recommended_next_stage"]["id"], "best")
        self.assertEqual(result["blocked_stages"][0]["stage_id"], "blocked")

    def test_tie_break_is_stable_by_input_order(self):
        result = evaluate({"operation_id": "op", "stages": [stage("first", 50), stage("second", 50)]})
        self.assertEqual(result["recommended_next_stage"]["id"], "first")

    def test_missing_evidence_blocks_stage(self):
        result = evaluate({"operation_id": "op", "stages": [stage("a", 50, evidence_refs=[])]})
        self.assertIsNone(result["recommended_next_stage"])
        self.assertEqual(result["blocked_stages"][0]["reason"], "required_evidence_missing")

    def test_skipped_dependency_does_not_satisfy_dependency(self):
        result = evaluate({"operation_id": "op", "stages": [
            {"id": "a", "status": "skipped", "priority": 1, "depends_on": [], "risk": "low"},
            stage("b", 50, ["a"])
        ]})
        self.assertIsNone(result["recommended_next_stage"])

    def test_unknown_dependency_fails_closed(self):
        result = evaluate({"operation_id": "op", "stages": [stage("a", 50, ["missing"])]})
        self.assertEqual(result["status"], "not_ready")
        self.assertIn("unknown_dependency:a:missing", result["errors"])

    def test_cycle_fails_closed(self):
        result = evaluate({"operation_id": "op", "stages": [stage("a", 50, ["b"]), stage("b", 40, ["a"])]})
        self.assertEqual(result["status"], "not_ready")
        self.assertTrue(any(item.startswith("dependency_cycle:") for item in result["errors"]))

    def test_high_risk_requires_human_review_handoff(self):
        result = evaluate({"operation_id": "op", "stages": [stage("a", 90, risk="critical")]})
        self.assertIn("obtain human review and approval", result["handoff_requirements"])

    def test_authorization_is_never_granted_or_execution_performed(self):
        result = evaluate({"operation_id": "op", "authorization_decision": {
            "decision": "allow", "operation_id": "op", "stage_id": "a"
        }, "stages": [stage("a", 90)]})
        self.assertFalse(result["authorization_granted"])
        self.assertFalse(result["execution_performed"])
        self.assertEqual(result["authorization_state"], "operation_and_stage_bound_allow_observed_not_granted_by_this_engine")

    def test_invalid_priority_fails_closed(self):
        result = evaluate({"operation_id": "op", "stages": [stage("a", 101)]})
        self.assertEqual(result["status"], "not_ready")


if __name__ == "__main__":
    unittest.main()
