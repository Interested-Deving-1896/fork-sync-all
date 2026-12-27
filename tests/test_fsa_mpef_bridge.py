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


def test_fixture_handoff_is_accepted_and_report_only():
    result = MODULE.validate_bundle(valid_bundle())
    assert result["valid"] is True
    assert result["request_id"] == "fsa-run-fixture-0001"
    assert result["recommendation_count"] == 1
    assert result["disposition"] == "human_review_required"
    assert result["provider_accessed"] is False
    assert result["mutations_performed"] is False


def test_request_rejects_provider_access_authorization():
    bundle = valid_bundle()
    bundle["request"]["authorization"]["provider_access"] = True
    with unittest.TestCase().assertRaises(MODULE.BridgeError):
        MODULE.validate_bundle(bundle)


def test_response_rejects_correlation_mismatch():
    bundle = valid_bundle()
    bundle["response"]["request_id"] = "different-request"
    with unittest.TestCase().assertRaises(MODULE.BridgeError):
        MODULE.validate_bundle(bundle)


def test_response_rejects_any_provider_or_mutation_activity():
    bundle = valid_bundle()
    bundle["response"]["safety"]["provider_accessed"] = True
    with unittest.TestCase().assertRaises(MODULE.BridgeError):
        MODULE.validate_bundle(bundle)


def test_plan_rejects_executable_actions_even_if_digest_is_recomputed():
    bundle = valid_bundle()
    bundle["plan"]["actions"] = [{"operation": "push"}]
    resign(bundle["plan"])
    with unittest.TestCase().assertRaises(MODULE.BridgeError):
        MODULE.validate_bundle(bundle)


def test_plan_rejects_canonical_provider_selection():
    bundle = valid_bundle()
    bundle["plan"]["canonical_source_selected"] = True
    resign(bundle["plan"])
    with unittest.TestCase().assertRaises(MODULE.BridgeError):
        MODULE.validate_bundle(bundle)


def test_plan_rejects_selected_provider_in_recommendation():
    bundle = valid_bundle()
    bundle["plan"]["recommendations"][0]["selected_provider"] = "gitlab-primary"
    resign(bundle["plan"])
    with unittest.TestCase().assertRaises(MODULE.BridgeError):
        MODULE.validate_bundle(bundle)


def test_plan_digest_detects_tampering():
    bundle = valid_bundle()
    bundle["plan"]["recommendations"][0]["reason"] = "altered after planning"
    with unittest.TestCase().assertRaises(MODULE.BridgeError):
        MODULE.validate_bundle(bundle)


def test_plan_requires_explicit_approval_gate():
    bundle = valid_bundle()
    bundle["plan"]["approval_required"] = False
    resign(bundle["plan"])
    with unittest.TestCase().assertRaises(MODULE.BridgeError):
        MODULE.validate_bundle(bundle)


def test_empty_recommendations_are_not_misreported_as_review_required():
    bundle = valid_bundle()
    bundle["plan"]["recommendations"] = []
    bundle["plan"]["recommendation_count"] = 0
    bundle["plan"]["human_review_required"] = False
    bundle["plan"]["status"] = "no_discrepancies_observed"
    resign(bundle["plan"])
    result = MODULE.validate_bundle(bundle)
    assert result["disposition"] == "no_discrepancies_observed"


def test_bundle_rejects_unknown_top_level_fields():
    bundle = valid_bundle()
    bundle["apply"] = True
    with unittest.TestCase().assertRaises(MODULE.BridgeError):
        MODULE.validate_bundle(bundle)
