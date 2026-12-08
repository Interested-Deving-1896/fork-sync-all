import copy
import importlib.util
import unittest
from pathlib import Path

MODULE = Path(__file__).resolve().parents[1] / "scripts" / "progress-audit.py"
SPEC = importlib.util.spec_from_file_location("progress_audit", MODULE)
progress_audit = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(progress_audit)


def bundle():
    revision = "a" * 40
    names = ["node-a", "node-b"]
    coverage = {
        "expected_stages": names, "observed_stages": names,
        "expected_child_workflows": names, "observed_child_workflows": names,
        "expected_contracts": names, "observed_contracts": names,
        "expected_bindings": names, "observed_bindings": names,
        "expected_dispatch_routes": names, "observed_dispatch_routes": names,
        "expected_writer_routes": names, "observed_writer_routes": names,
        "unresolved_dynamic_routes": [],
    }
    required = [
        check for tier in progress_audit.TIERS
        for check in progress_audit.REQUIRED_CHECKS[tier]
    ]
    return {
        "schema_version": "1.0",
        "repository": {"full_name": "example/fsa", "revision": revision},
        "evaluated_at": "2026-12-07T12:00:00Z",
        "coverage": coverage,
        "evidence": [{
            "id": "ev-1", "admission": "admitted", "revision": revision,
            "source": "fixture://progress-audit", "digest": "b" * 64,
            "observed_at": "2026-12-07T11:59:00Z",
            "max_age_seconds": 3600, "coverage_complete": True,
        }],
        "checks": [
            {"id": check, "status": "passed", "evidence_refs": ["ev-1"]}
            for check in required
        ],
    }


class ProgressAuditTests(unittest.TestCase):
    def test_complete_fixture_reaches_live_candidate_but_never_authorizes(self):
        report = progress_audit.evaluate(bundle())
        self.assertEqual(report["highest_eligible_tier"], "live_candidate")
        self.assertFalse(report["authority"]["authorization_granted"])
        self.assertFalse(report["authority"]["live_run_permitted"])
        self.assertFalse(report["authority"]["dispatch_performed"])

    def test_incomplete_writer_coverage_blocks_every_tier(self):
        data = bundle()
        data["coverage"]["observed_writer_routes"] = ["node-a"]
        report = progress_audit.evaluate(data)
        self.assertIsNone(report["highest_eligible_tier"])
        self.assertFalse(report["tiers"][0]["ready"])
        self.assertTrue(any("writer_routes" in x for x in report["tiers"][0]["blockers"]))

    def test_unresolved_dynamic_route_blocks_audit(self):
        data = bundle()
        data["coverage"]["unresolved_dynamic_routes"] = ["scripts/dispatch-dynamic.sh"]
        report = progress_audit.evaluate(data)
        self.assertFalse(report["tiers"][0]["ready"])

    def test_empty_expected_inventory_blocks_audit(self):
        data = bundle()
        data["coverage"]["expected_stages"] = []
        data["coverage"]["observed_stages"] = []
        report = progress_audit.evaluate(data)
        self.assertFalse(report["tiers"][0]["ready"])
        self.assertTrue(any("expected inventory is empty" in x for x in report["tiers"][0]["blockers"]))

    def test_stale_evidence_blocks_audit(self):
        data = bundle()
        data["evidence"][0]["observed_at"] = "2026-12-06T00:00:00Z"
        report = progress_audit.evaluate(data)
        self.assertFalse(report["tiers"][0]["ready"])
        self.assertTrue(report["evidence_findings"])

    def test_missing_rehearsal_check_blocks_rehearsal_and_live(self):
        data = bundle()
        data["checks"] = [x for x in data["checks"] if x["id"] != "rehearsal_zero_mutations_proven"]
        report = progress_audit.evaluate(data)
        ready = {x["tier"]: x["ready"] for x in report["tiers"]}
        self.assertTrue(ready["plan_ready"])
        self.assertFalse(ready["rehearsal_ready"])
        self.assertFalse(ready["live_candidate"])

    def test_failed_check_does_not_become_ready(self):
        data = bundle()
        next(x for x in data["checks"] if x["id"] == "plan_no_child_dispatch")["status"] = "unknown"
        report = progress_audit.evaluate(data)
        self.assertFalse(report["tiers"][2]["ready"])
        self.assertEqual(report["highest_eligible_tier"], "offline_simulation_ready")

    def test_revision_mismatch_rejects_evidence(self):
        data = bundle()
        data["evidence"][0]["revision"] = "c" * 40
        report = progress_audit.evaluate(data)
        self.assertFalse(report["tiers"][0]["ready"])

    def test_duplicate_coverage_entry_is_rejected(self):
        data = bundle()
        data["coverage"]["observed_stages"].append("node-a")
        with self.assertRaises(progress_audit.AuditError):
            progress_audit.evaluate(data)

    def test_duplicate_json_keys_are_rejected(self):
        with self.assertRaises(progress_audit.AuditError):
            progress_audit._unique_json_object([("a", 1), ("a", 2)])


if __name__ == "__main__":
    unittest.main()
