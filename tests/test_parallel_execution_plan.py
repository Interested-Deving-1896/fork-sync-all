"""Offline tests for the FSA parallel execution and runner handoff planner."""
import importlib.util
from pathlib import Path
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "parallel-execution-plan.py"
SPEC = importlib.util.spec_from_file_location("parallel_execution_plan", SCRIPT)
MODULE = importlib.util.module_from_spec(SPEC)
assert SPEC and SPEC.loader
SPEC.loader.exec_module(MODULE)


def fixture():
    return {
        "schema_version": "1.0",
        "operation_id": "op-test-001",
        "max_parallelism": 2,
        "tasks": [
            {"task_id": "build", "required_capabilities": ["linux"], "minimum_trust": "standard"},
            {"task_id": "test", "depends_on": ["build"], "required_capabilities": ["linux"]},
            {"task_id": "docs", "required_capabilities": ["docs"]},
        ],
        "runner_pools": [
            {"pool_id": "pool-linux", "profile_id": "linux", "available_slots": 2,
             "capabilities": ["linux"], "trust_level": "standard"},
            {"pool_id": "pool-docs", "profile_id": "docs", "available_slots": 1,
             "capabilities": ["docs"], "trust_level": "untrusted"},
        ],
    }


class ParallelExecutionPlanTests(unittest.TestCase):
    def test_deterministic_bounded_waves_and_dependency_barrier(self):
        first = MODULE.build_plan(fixture())
        second = MODULE.build_plan(fixture())
        self.assertEqual(first, second)
        self.assertEqual(len(first["waves"][0]), 2)
        self.assertEqual([x["task_id"] for x in first["waves"][1]], ["test"])
        self.assertTrue(first["plan_only"])
        self.assertFalse(first["dispatch_enabled"])
        self.assertFalse(first["runner_allocation_enabled"])

    def test_runner_handoff_requires_dependency_and_digest(self):
        doc = fixture()
        doc["handoffs"] = [{
            "source_task": "build", "target_task": "test",
            "artifact_ref": "artifact://build/output",
            "artifact_sha256": "a" * 64,
        }]
        plan = MODULE.build_plan(doc)
        self.assertEqual(plan["handoffs"][0]["source_pool_id"], "pool-linux")
        self.assertFalse(plan["handoffs"][0]["credential_transfer"])
        doc["handoffs"][0]["artifact_sha256"] = "not-a-digest"
        with self.assertRaises(MODULE.PlanError):
            MODULE.build_plan(doc)

    def test_rejects_cycles_unknown_dependencies_and_missing_capacity(self):
        doc = fixture()
        doc["tasks"][0]["depends_on"] = ["test"]
        with self.assertRaises(MODULE.PlanError):
            MODULE.build_plan(doc)
        doc = fixture()
        doc["tasks"][0]["depends_on"] = ["missing"]
        with self.assertRaises(MODULE.PlanError):
            MODULE.build_plan(doc)
        doc = fixture()
        doc["runner_pools"][0]["available_slots"] = 0
        with self.assertRaises(MODULE.PlanError):
            MODULE.build_plan(doc)

    def test_rejects_trust_escalation_and_duplicate_ids(self):
        doc = fixture()
        doc["tasks"][0]["minimum_trust"] = "privileged"
        with self.assertRaises(MODULE.PlanError):
            MODULE.build_plan(doc)
        doc = fixture()
        doc["tasks"].append(dict(doc["tasks"][0]))
        with self.assertRaises(MODULE.PlanError):
            MODULE.build_plan(doc)


if __name__ == "__main__":
    unittest.main()
