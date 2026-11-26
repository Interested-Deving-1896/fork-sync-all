"""Offline tests for the read-only Dependency Risk evidence adapter."""
from datetime import date, datetime, timezone
import unittest

from scripts.technical_debt_evidence import EvidenceError, normalize_dependency_report


def report(**overrides):
    value = {
        "schema_version": 1,
        "generated_at": "2026-11-26T08:00:00+00:00",
        "inventory": {"example-org": 1, "example-user": 1},
        "coverage": {
            "example-org": {"mode": "organization-aggregate"},
            "example-user": {
                "mode": "admitted-projects", "projects": 2,
                "enabled": 1, "disabled": 1, "unavailable": 0,
            },
        },
        "alerts": [{
            "namespace": "example-org", "repository": "example-org/service",
            "number": 7, "severity": "high", "package": "sample",
            "ecosystem": "npm", "manifest": "package-lock.json",
            "summary": "Example advisory", "url": "https://example.invalid/advisory",
        }],
        "exempt_alerts": [],
    }
    value.update(overrides)
    return value


class DependencyEvidenceTests(unittest.TestCase):
    def normalize(self, source=None, **kwargs):
        return normalize_dependency_report(
            source or report(), source_run_id="123456",
            source_revision="a" * 40, today=date(2026, 11, 26), **kwargs
        )

    def test_normalizes_alert_as_evidence_not_debt(self):
        result = self.normalize()
        self.assertEqual(result["signal_count"], 1)
        self.assertEqual(result["technical_debt_records_created"], 0)
        self.assertEqual(
            result["signals"][0]["classification"],
            "security-evidence-not-automatically-technical-debt",
        )

    def test_complete_coverage_is_explicit(self):
        self.assertTrue(self.normalize()["coverage_complete"])

    def test_unavailable_admitted_project_makes_coverage_partial(self):
        source = report()
        source["coverage"]["example-user"]["unavailable"] = 1
        source["coverage"]["example-user"]["enabled"] = 0
        result = self.normalize(source)
        self.assertFalse(result["coverage_complete"])
        self.assertEqual(result["coverage"]["example-user"]["state"], "partial")

    def test_missing_coverage_is_unknown_not_zero(self):
        source = report()
        del source["coverage"]["example-org"]
        result = self.normalize(source)
        self.assertFalse(result["coverage_complete"])
        self.assertEqual(result["coverage"]["example-org"]["state"], "unknown")

    def test_stale_report_is_not_complete(self):
        source = report(generated_at="2026-11-01T00:00:00Z")
        result = self.normalize(source)
        self.assertEqual(result["source"]["freshness"], "stale")
        self.assertFalse(result["coverage_complete"])

    def test_duplicate_alert_identity_fails(self):
        source = report()
        source["alerts"].append(dict(source["alerts"][0]))
        with self.assertRaisesRegex(EvidenceError, "duplicate"):
            self.normalize(source)

    def test_unknown_namespace_fails(self):
        source = report()
        source["alerts"][0]["namespace"] = "not-in-inventory"
        with self.assertRaisesRegex(EvidenceError, "unknown namespace"):
            self.normalize(source)

    def test_inconsistent_coverage_fails(self):
        source = report()
        source["coverage"]["example-user"]["enabled"] = 2
        with self.assertRaisesRegex(EvidenceError, "do not reconcile"):
            self.normalize(source)

    def test_timezone_is_required(self):
        source = report(generated_at="2026-11-26T08:00:00")
        with self.assertRaisesRegex(EvidenceError, "timezone"):
            self.normalize(source)

    def test_empty_alerts_do_not_claim_zero_debt(self):
        source = report(alerts=[])
        result = self.normalize(source)
        self.assertEqual(result["signal_count"], 0)
        self.assertEqual(result["technical_debt_records_created"], 0)
        self.assertIn("not evidence of zero technical debt", result["limitations"][1])

    def test_invalid_provenance_fails(self):
        with self.assertRaisesRegex(EvidenceError, "full 40-character"):
            normalize_dependency_report(
                report(), source_run_id="123456", source_revision="short",
                today=date(2026, 11, 26),
            )


    def test_exempt_alerts_are_preserved_as_signals(self):
        source = report()
        source["inventory"]["example-org"] = 2
        exempt = dict(source["alerts"][0], number=8)
        source["exempt_alerts"] = [exempt]
        result = self.normalize(source)
        self.assertEqual(result["signal_count"], 2)
        self.assertTrue(next(
            item for item in result["signals"] if item["source_alert_number"] == 8
        )["policy_exception"])

    def test_alert_count_mismatch_fails_closed(self):
        source = report()
        source["inventory"]["example-org"] = 2
        with self.assertRaisesRegex(EvidenceError, "do not reconcile"):
            self.normalize(source)


if __name__ == "__main__":
    unittest.main()
