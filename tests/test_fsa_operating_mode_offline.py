import importlib.util
import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def load_module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


route = load_module("fsa_safest_route", ROOT / "scripts/fsa_safest_route.py")
detector = load_module("fsa_mode_detect", ROOT / "scripts/fsa_mode_detect.py")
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


class ModeDetectionTests(unittest.TestCase):
    def evidence(self, kind, value, **overrides):
        item = {"kind": kind, "result": value, "trust": "verified",
                "observed_at": "2026-12-01T12:00:00Z",
                "expires_at": "2026-12-01T14:00:00Z"}
        item.update(overrides)
        return item

    def test_verified_evidence_establishes_independent_dimensions(self):
        result = detector.detect({"evaluation_time": "2026-12-01T13:00:00Z",
            "evidence": [self.evidence("managed_state", "managed"),
                         self.evidence("node_role", "mirror")]})
        self.assertEqual((result["mode"], result["node_role"], result["classification"]),
                         ("managed", "mirror", "verified"))

    def test_missing_evidence_is_unknown_not_autonomous(self):
        result = detector.detect({"evaluation_time": "2026-12-01T13:00:00Z", "evidence": []})
        self.assertEqual(result["mode"], "unknown")
        self.assertEqual(result["node_role"], "unknown")

    def test_conflicting_evidence_is_not_silently_resolved(self):
        result = detector.detect({"evaluation_time": "2026-12-01T13:00:00Z",
            "evidence": [self.evidence("managed_state", "managed"),
                         self.evidence("managed_state", "autonomous")]})
        self.assertEqual(result["classification"], "conflicting")
        self.assertEqual(result["mode"], "unknown")

    def test_unhashable_evidence_value_is_rejected_safely(self):
        result = detector.detect({"evaluation_time": "2026-12-01T13:00:00Z",
            "evidence": [self.evidence("managed_state", ["managed"])]})
        self.assertEqual(result["mode"], "unknown")

    def test_untrusted_evidence_does_not_classify(self):
        result = detector.detect({"evaluation_time": "2026-12-01T13:00:00Z",
            "evidence": [self.evidence("managed_state", "autonomous", trust="unverified")]})
        self.assertEqual(result["mode"], "unknown")

    def test_expired_evidence_is_stale(self):
        result = detector.detect({"evaluation_time": "2026-12-01T15:00:00Z",
            "evidence": [self.evidence("managed_state", "autonomous")]})
        self.assertEqual(result["mode"], "unknown")
        self.assertEqual(result["classification"], "stale")

    def test_malformed_request_is_unknown(self):
        self.assertEqual(detector.detect([])["classification"], "unknown")

    def test_partial_verified_evidence_does_not_verify_overall_classification(self):
        result = detector.detect({
            "evaluation_time": "2026-12-01T13:00:00Z",
            "evidence": [self.evidence("managed_state", "managed")],
        })
        self.assertEqual(result["mode"], "managed")
        self.assertEqual(result["node_role"], "unknown")
        self.assertEqual(result["classification"], "unknown")
        self.assertIn("NODE_ROLE_NOT_ESTABLISHED", result["reason_codes"])

    def test_future_observation_is_not_accepted_as_verified(self):
        result = detector.detect({
            "evaluation_time": "2026-12-01T13:00:00Z",
            "evidence": [self.evidence(
                "managed_state", "autonomous",
                observed_at="2026-12-01T13:01:00Z",
            )],
        })
        self.assertEqual(result["mode"], "unknown")
        self.assertEqual(result["classification"], "stale")

    def test_conflicting_node_roles_are_not_silently_resolved(self):
        result = detector.detect({
            "evaluation_time": "2026-12-01T13:00:00Z",
            "evidence": [
                self.evidence("managed_state", "managed"),
                self.evidence("node_role", "mirror"),
                self.evidence("node_role", "source"),
            ],
        })
        self.assertEqual(result["mode"], "managed")
        self.assertEqual(result["node_role"], "unknown")
        self.assertEqual(result["classification"], "conflicting")
        self.assertIn("CONFLICTING_ROLE", result["reason_codes"])

    def test_malformed_evidence_collection_does_not_classify(self):
        result = detector.detect({
            "evaluation_time": "2026-12-01T13:00:00Z",
            "evidence": {"kind": "managed_state", "result": "autonomous"},
        })
        self.assertEqual(result["mode"], "unknown")
        self.assertEqual(result["node_role"], "unknown")
        self.assertEqual(result["classification"], "unknown")
        self.assertIn("UNTRUSTED_OR_UNRECOGNIZED_EVIDENCE", result["reason_codes"])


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

    def test_malformed_request_holds(self):
        self.assertEqual(route.select_route([])["outcome"], "hold")

    def test_empty_candidates_hold(self):
        self.assertEqual(route.select_route({"routes": []})["outcome"], "hold")


class ContractFixtureTests(unittest.TestCase):
    def test_shared_v1_schema_and_fixture_are_present_and_versioned(self):
        schema = json.loads((ROOT / "schemas/fsa-operating-mode.v1.schema.json").read_text())
        fixture = json.loads((ROOT / "tests/fixtures/fsa-operating-mode.v1.json").read_text())
        self.assertEqual(schema["properties"]["contract_version"]["const"], "1.0.0")
        self.assertEqual(fixture["contract_version"], "1.0.0")
        self.assertEqual(fixture["decision"]["authority"], "advisory-policy-evaluation")
        self.assertIsNone(fixture["route"])


class InventoryTests(unittest.TestCase):
    def test_inventory_finds_direct_consumers_and_marks_scope(self):
        result = inventory.inventory(ROOT)
        self.assertEqual(result["status"], "scoped_scan_not_proof_of_completeness")
        paths = {item["path"] for item in result["matches"]}
        self.assertIn("scripts/includes/fsa-mode.sh", paths)
        self.assertIn("scripts/includes/fsa-node-identity.sh", paths)


if __name__ == "__main__":
    unittest.main()
