import copy
import importlib.util
import json
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "fsa_mpef_bridge.py"
SPEC = importlib.util.spec_from_file_location("fsa_mpef_bridge", SCRIPT)
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)
FIXTURE = Path(__file__).resolve().parent / "fixtures" / "mpef-bridge-v1.json"


def valid_bundle():
    return json.loads(FIXTURE.read_text(encoding="utf-8"))


def resign(plan):
    plan["plan_sha256"] = MODULE._canonical_digest(plan)


class BridgeContractTests(unittest.TestCase):
    def test_fixture_handoff_is_accepted_and_report_only(self):
        result = MODULE.validate_bundle(valid_bundle())
        self.assertTrue(result["valid"])
        self.assertEqual(result["request_id"], "fsa-run-fixture-0001")
        self.assertEqual(result["recommendation_count"], 1)
        self.assertEqual(result["disposition"], "human_review_required")
        self.assertIs(result["provider_accessed"], False)
        self.assertIs(result["mutations_performed"], False)

    def test_request_rejects_provider_access_authorization(self):
        bundle = valid_bundle()
        bundle["request"]["authorization"]["provider_access"] = True
        with self.assertRaises(MODULE.BridgeError):
            MODULE.validate_bundle(bundle)

    def test_response_rejects_correlation_mismatch(self):
        bundle = valid_bundle()
        bundle["response"]["request_id"] = "different-request"
        with self.assertRaises(MODULE.BridgeError):
            MODULE.validate_bundle(bundle)

    def test_response_rejects_any_provider_or_mutation_activity(self):
        bundle = valid_bundle()
        bundle["response"]["safety"]["provider_accessed"] = True
        with self.assertRaises(MODULE.BridgeError):
            MODULE.validate_bundle(bundle)

    def test_report_requires_explicit_false_safety_declarations(self):
        bundle = valid_bundle()
        del bundle["response"]["report"]["provider_accessed"]
        with self.assertRaises(MODULE.BridgeError):
            MODULE.validate_bundle(bundle)

    def test_plan_rejects_executable_actions_even_if_digest_is_recomputed(self):
        bundle = valid_bundle()
        bundle["plan"]["actions"] = [{"operation": "push"}]
        resign(bundle["plan"])
        with self.assertRaises(MODULE.BridgeError):
            MODULE.validate_bundle(bundle)

    def test_plan_rejects_canonical_provider_selection(self):
        bundle = valid_bundle()
        bundle["plan"]["canonical_source_selected"] = True
        resign(bundle["plan"])
        with self.assertRaises(MODULE.BridgeError):
            MODULE.validate_bundle(bundle)

    def test_plan_rejects_selected_provider_in_recommendation(self):
        bundle = valid_bundle()
        bundle["plan"]["recommendations"][0]["selected_provider"] = "gitlab-primary"
        resign(bundle["plan"])
        with self.assertRaises(MODULE.BridgeError):
            MODULE.validate_bundle(bundle)

    def test_plan_digest_detects_tampering(self):
        bundle = valid_bundle()
        bundle["plan"]["recommendations"][0]["reason"] = "altered after planning"
        with self.assertRaises(MODULE.BridgeError):
            MODULE.validate_bundle(bundle)

    def test_recommendation_provenance_must_match_source_report(self):
        bundle = valid_bundle()
        bundle["plan"]["recommendations"][0]["source_report_id"] = "unrelated-report"
        resign(bundle["plan"])
        with self.assertRaisesRegex(MODULE.BridgeError, "source provenance"):
            MODULE.validate_bundle(bundle)

    def test_recommendation_must_reference_an_existing_source_index(self):
        bundle = valid_bundle()
        bundle["plan"]["recommendations"][0]["source_report_index"] = 99
        resign(bundle["plan"])
        with self.assertRaisesRegex(MODULE.BridgeError, "existing source report"):
            MODULE.validate_bundle(bundle)

    def test_plan_requires_explicit_approval_gate(self):
        bundle = valid_bundle()
        bundle["plan"]["approval_required"] = False
        resign(bundle["plan"])
        with self.assertRaises(MODULE.BridgeError):
            MODULE.validate_bundle(bundle)

    def test_empty_recommendations_are_not_misreported_as_review_required(self):
        bundle = valid_bundle()
        bundle["plan"]["recommendations"] = []
        bundle["plan"]["recommendation_count"] = 0
        bundle["plan"]["human_review_required"] = False
        bundle["plan"]["status"] = "no_discrepancies_observed"
        resign(bundle["plan"])
        result = MODULE.validate_bundle(bundle)
        self.assertEqual(result["disposition"], "no_discrepancies_observed")

    def test_bundle_rejects_unknown_top_level_fields(self):
        bundle = valid_bundle()
        bundle["apply"] = True
        with self.assertRaises(MODULE.BridgeError):
            MODULE.validate_bundle(bundle)


if __name__ == "__main__":
    unittest.main()
