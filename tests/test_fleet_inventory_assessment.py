"""Offline tests for provider-neutral fleet inventory assessment."""
import importlib.util
from datetime import datetime, timezone, timedelta
from pathlib import Path
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "fleet-inventory-assessment.py"
SPEC = importlib.util.spec_from_file_location("fleet_inventory_assessment", SCRIPT)
MODULE = importlib.util.module_from_spec(SPEC)
assert SPEC and SPEC.loader
SPEC.loader.exec_module(MODULE)

NOW = datetime(2026, 12, 5, 12, 0, tzinfo=timezone.utc)


def fixture(state="verified", completeness="complete", age=60):
    observed = (NOW - timedelta(seconds=age)).isoformat().replace("+00:00", "Z")
    return {
        "schema_version": "1.0",
        "operation_id": "fleet-op-001",
        "max_age_seconds": 3600,
        "requirements": [
            {"capability": "btrfs"},
            {"capability": "dwarfs_fuse"},
        ],
        "sources": [{
            "source_id": "bdfs-main",
            "source_kind": "bdfs",
            "source_revision": "abcdef0123456",
            "observed_at": observed,
            "completeness": completeness,
        }],
        "observations": [{
            "source_id": "bdfs-main",
            "resources": [{
                "resource_id": "host-a",
                "resource_kind": "bdfs-runtime",
                "capabilities": [
                    {"name": "btrfs", "state": state, "evidence_ref": "evidence://btrfs"},
                    {"name": "dwarfs_fuse", "state": state, "evidence_ref": "evidence://dwarfs"},
                ],
            }],
        }],
    }


class FleetInventoryAssessmentTests(unittest.TestCase):
    def test_ready_requires_fresh_verified_evidence_and_complete_source(self):
        report = MODULE.assess(fixture(), NOW)
        self.assertEqual(report["assessment_state"], "assessed")
        self.assertEqual(report["resources"][0]["migration_readiness"], "ready")
        self.assertEqual(report["coverage"]["repository_mutations"], 0)

    def test_declared_or_probed_is_not_verified(self):
        for state in ("declared", "observed", "probed", "unknown"):
            with self.subTest(state=state):
                report = MODULE.assess(fixture(state=state), NOW)
                self.assertEqual(report["resources"][0]["migration_readiness"], "inconclusive")

    def test_unsupported_blocks_and_conflicting_evidence_is_inconclusive(self):
        report = MODULE.assess(fixture(state="unsupported"), NOW)
        self.assertEqual(report["resources"][0]["migration_readiness"], "blocked")
        doc = fixture()
        doc["sources"].append({
            "source_id": "other-source", "source_kind": "gitlab",
            "source_revision": "1234567", "observed_at": NOW.isoformat(),
            "completeness": "complete",
        })
        doc["observations"].append({
            "source_id": "other-source",
            "resources": [{
                "resource_id": "host-a", "resource_kind": "bdfs-runtime",
                "capabilities": [{"name": "btrfs", "state": "unsupported"}],
            }],
        })
        report = MODULE.assess(doc, NOW)
        self.assertEqual(report["resources"][0]["migration_readiness"], "inconclusive")
        self.assertEqual(report["resources"][0]["capabilities"][0]["state"], "conflict")

    def test_stale_and_partial_sources_never_report_ready(self):
        self.assertEqual(MODULE.assess(fixture(age=7200), NOW)["resources"][0]["migration_readiness"], "inconclusive")
        partial = MODULE.assess(fixture(completeness="partial"), NOW)
        self.assertEqual(partial["assessment_state"], "partial")
        self.assertEqual(partial["resources"][0]["migration_readiness"], "inconclusive")

    def test_rejects_unknown_sources_duplicate_requirements_and_naive_time(self):
        doc = fixture()
        doc["observations"][0]["source_id"] = "missing"
        with self.assertRaises(MODULE.AssessmentError):
            MODULE.assess(doc, NOW)
        doc = fixture()
        doc["requirements"].append({"capability": "btrfs"})
        with self.assertRaises(MODULE.AssessmentError):
            MODULE.assess(doc, NOW)
        doc = fixture()
        doc["sources"][0]["observed_at"] = "2026-12-05T12:00:00"
        with self.assertRaises(MODULE.AssessmentError):
            MODULE.assess(doc, NOW)


if __name__ == "__main__":
    unittest.main()
