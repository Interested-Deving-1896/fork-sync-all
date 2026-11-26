"""Offline tests for the Technical Debt Engine inventory foundation."""
from datetime import date
import unittest
from scripts.technical_debt import InventoryError, validate_inventory

def item(**overrides):
    value = {
        "id": "TD-001", "title": "Replace implicit provider coupling",
        "description": "A shared adapter assumes GitHub-specific response fields.",
        "category": "architecture", "scope": "fsa-api/core/adapters",
        "evidence": ["tests/fixtures/provider-response.json", "DOCS/architecture.md"],
        "owner": "platform", "status": "planned", "discovered_at": "2026-11-20",
        "impact": 4, "urgency": 3, "recurrence": 2, "effort": 2,
    }
    value.update(overrides)
    return value

class TechnicalDebtTests(unittest.TestCase):
    def test_empty_inventory_is_valid(self):
        report = validate_inventory({"schema_version": 1, "items": []})
        self.assertTrue(report["inventory_valid"])
        self.assertEqual(report["item_count"], 0)

    def test_priority_score_is_transparent_and_sorted(self):
        report = validate_inventory({"schema_version": 1, "items": [
            item(), item(id="TD-002", title="Higher risk", impact=5, urgency=5, recurrence=5, effort=1)]})
        self.assertEqual(report["items"][0]["id"], "TD-002")
        self.assertEqual(report["items"][1]["priority_score"], 12.0)

    def test_duplicate_ids_fail(self):
        with self.assertRaisesRegex(InventoryError, "duplicate"):
            validate_inventory({"schema_version": 1, "items": [item(), item()]})

    def test_missing_evidence_fails(self):
        with self.assertRaisesRegex(InventoryError, "evidence"):
            validate_inventory({"schema_version": 1, "items": [item(evidence=[])]})

    def test_out_of_range_dimension_fails(self):
        with self.assertRaisesRegex(InventoryError, "impact"):
            validate_inventory({"schema_version": 1, "items": [item(impact=6)]})

    def test_accepted_debt_requires_explicit_review(self):
        with self.assertRaisesRegex(InventoryError, "decision"):
            validate_inventory({"schema_version": 1, "items": [item(status="accepted")]})

    def test_accepted_debt_expired_review_fails(self):
        accepted = item(status="accepted", decision={"rationale": "Temporary bridge.",
            "accepted_by": "architecture-owner", "review_by": "2026-11-01"})
        with self.assertRaisesRegex(InventoryError, "expired"):
            validate_inventory({"schema_version": 1, "items": [accepted]}, today=date(2026, 11, 26))

    def test_resolved_debt_requires_evidence(self):
        with self.assertRaisesRegex(InventoryError, "resolution_evidence"):
            validate_inventory({"schema_version": 1, "items": [item(status="resolved")]})

    def test_valid_accepted_debt_is_counted(self):
        accepted = item(status="accepted", decision={"rationale": "Compatibility bridge.",
            "accepted_by": "architecture-owner", "review_by": "2027-01-31"})
        report = validate_inventory({"schema_version": 1, "items": [accepted]}, today=date(2026, 11, 26))
        self.assertEqual(report["status_counts"]["accepted"], 1)

if __name__ == "__main__":
    unittest.main()
