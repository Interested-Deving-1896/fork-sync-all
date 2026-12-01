import importlib.util
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def load_module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


route = load_module("fsa_safest_route", ROOT / "scripts/fsa_safest_route.py")
inventory = load_module("fsa_mode_consumer_inventory", ROOT / "scripts/fsa_mode_consumer_inventory.py")


def candidate(identifier, **overrides):
    value = {
        "id": identifier, "trusted": True, "evidence_fresh": True,
        "scope_verified": True, "credential_minimal": True,
        "reversible": True, "policy_compatible": True,
        "blast_radius": 10, "external_dependencies": 1, "locality_rank": 0,
    }
    value.update(overrides)
    return value


class SafestRouteTests(unittest.TestCase):
    def test_selects_lowest_risk_route_deterministically(self):
        request = {"routes": [candidate("remote", blast_radius=20),
                              candidate("local", blast_radius=5)]}
        expected = {"recommendation_only": True, "outcome": "recommend",
                    "selected_route": "local", "reason_codes": [
                        "LOWEST_RISK_ELIGIBLE_ROUTE", "ADVISORY_ONLY"], "alternatives": ["remote"]}
        self.assertEqual(route.select_route(request), expected)
        self.assertEqual(route.select_route(request), expected)

    def test_unknown_or_false_safety_fact_holds(self):
        result = route.select_route({"routes": [candidate("unknown", trusted=None)]})
        self.assertEqual(result["outcome"], "hold")
        self.assertIsNone(result["selected_route"])
        self.assertIn("NO_ROUTE_PROVEN_SAFE", result["reason_codes"])

    def test_route_recommendation_is_not_authorization(self):
        result = route.select_route({"routes": [candidate("write")]})
        self.assertTrue(result["recommendation_only"])
        self.assertIn("ADVISORY_ONLY", result["reason_codes"])

    def test_invalid_metrics_hold(self):
        result = route.select_route({"routes": [candidate("bad", blast_radius=1000)]})
        self.assertEqual(result["outcome"], "hold")

    def test_empty_candidates_hold(self):
        self.assertEqual(route.select_route({"routes": []})["outcome"], "hold")


class InventoryTests(unittest.TestCase):
    def test_inventory_finds_direct_consumers_and_marks_scope(self):
        result = inventory.inventory(ROOT)
        self.assertEqual(result["status"], "scoped_scan_not_proof_of_completeness")
        paths = {item["path"] for item in result["matches"]}
        self.assertIn("scripts/includes/fsa-mode.sh", paths)
        self.assertIn("scripts/includes/fsa-node-identity.sh", paths)


if __name__ == "__main__":
    unittest.main()
