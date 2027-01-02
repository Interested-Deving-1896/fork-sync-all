import copy
import json
import unittest
from pathlib import Path
from scripts.agnostic_runner_chainloader import PlanError, build_plan

FIXTURE = Path(__file__).parent / "fixtures" / "agnostic-runner-chainloader" / "plan.json"

class RunnerChainloaderTests(unittest.TestCase):
    def setUp(self):
        self.doc = json.loads(FIXTURE.read_text(encoding="utf-8"))

    def test_deterministic_and_dependency_ordered(self):
        a = build_plan(self.doc)
        self.assertEqual(a, build_plan(copy.deepcopy(self.doc)))
        self.assertEqual([s["stage_id"] for s in a["stages"]], ["build", "test"])
        self.assertEqual(a["chain_status"], "planned")
        self.assertFalse(a["execution_enabled"])
        self.assertEqual(a["stages"][1]["selected_profile"], "synthetic-disposable-vm")

    def test_container_does_not_meet_disposable_vm_requirement(self):
        stage = build_plan(self.doc)["stages"][1]
        self.assertNotIn("synthetic-container", stage["eligible_profiles"])

    def test_stale_evidence_blocks_stage(self):
        d = copy.deepcopy(self.doc)
        d["runner_profiles"][1]["valid_until"] = "2026-12-31T23:59:59Z"
        self.assertEqual(build_plan(d)["chain_status"], "blocked")

    def test_unknown_contamination_and_unverified_evidence_fail_closed(self):
        d = copy.deepcopy(self.doc)
        d["runner_profiles"][1]["contaminated"] = None
        d["runner_profiles"][1]["evidence_status"] = "observed"
        self.assertEqual(build_plan(d)["stages"][1]["eligible_profiles"], [])

    def test_cycle_and_unknown_dependency_rejected(self):
        d = copy.deepcopy(self.doc)
        d["stages"][0]["depends_on"] = ["test"]
        with self.assertRaisesRegex(PlanError, "cycle"):
            build_plan(d)
        d = copy.deepcopy(self.doc)
        d["stages"][0]["depends_on"] = ["missing"]
        with self.assertRaisesRegex(PlanError, "unknown stage"):
            build_plan(d)

    def test_duplicate_stage_and_profile_ids_rejected(self):
        d = copy.deepcopy(self.doc)
        d["stages"][1]["id"] = "build"
        with self.assertRaisesRegex(PlanError, "duplicate stage"):
            build_plan(d)
        d = copy.deepcopy(self.doc)
        d["runner_profiles"][1]["profile_id"] = "synthetic-container"
        with self.assertRaisesRegex(PlanError, "duplicate runner"):
            build_plan(d)

    def test_retries_require_idempotency_and_safety(self):
        d = copy.deepcopy(self.doc)
        d["stages"][0]["max_attempts"] = 2
        with self.assertRaisesRegex(PlanError, "retries require"):
            build_plan(d)

    def test_secret_bearing_fields_rejected(self):
        d = copy.deepcopy(self.doc)
        d["runner_profiles"][0]["access_token"] = "synthetic"
        with self.assertRaisesRegex(PlanError, "secret-bearing"):
            build_plan(d)

    def test_authorization_is_never_inferred(self):
        p = build_plan(self.doc)
        self.assertTrue(all(s["authorization_status"] == "not_evaluated" for s in p["stages"]))

    def test_profile_input_order_does_not_change_plan(self):
        d = copy.deepcopy(self.doc)
        d["runner_profiles"].reverse()
        self.assertEqual(build_plan(self.doc), build_plan(d))

    def test_malformed_profile_qualification_is_rejected(self):
        d = copy.deepcopy(self.doc)
        d["runner_profiles"][0]["qualification"] = []
        with self.assertRaisesRegex(PlanError, "qualification is invalid"):
            build_plan(d)

    def test_malformed_profile_capabilities_are_rejected(self):
        d = copy.deepcopy(self.doc)
        d["runner_profiles"][0]["capabilities"] = [["nested"]]
        with self.assertRaisesRegex(PlanError, "capabilities"):
            build_plan(d)

    def test_profile_schema_rejects_missing_and_unknown_fields(self):
        d = copy.deepcopy(self.doc)
        del d["runner_profiles"][0]["health"]
        with self.assertRaisesRegex(PlanError, "schema-defined fields"):
            build_plan(d)
        d = copy.deepcopy(self.doc)
        d["runner_profiles"][0]["unexpected"] = True
        with self.assertRaisesRegex(PlanError, "schema-defined fields"):
            build_plan(d)

    def test_malformed_stage_minimum_qualification_is_rejected(self):
        d = copy.deepcopy(self.doc)
        d["stages"][0]["minimum_qualification"] = []
        with self.assertRaisesRegex(PlanError, "minimum_qualification"):
            build_plan(d)

    def test_non_string_profile_status_values_are_rejected(self):
        for field, value in (("evidence_status", []), ("health", {})):
            d = copy.deepcopy(self.doc)
            d["runner_profiles"][0][field] = value
            with self.subTest(field=field):
                with self.assertRaisesRegex(PlanError, "invalid"):
                    build_plan(d)

if __name__ == "__main__":
    unittest.main()
