"""Tests for the read-only Claim Calibration Engine."""
import importlib.util
from pathlib import Path

MODULE = Path(__file__).resolve().parents[1] / "scripts" / "claim_calibration.py"
spec = importlib.util.spec_from_file_location("claim_calibration", MODULE)
calibration = importlib.util.module_from_spec(spec)
spec.loader.exec_module(calibration)

def evidence(state="completed", coverage="complete", fresh=True, verification="verified"):
    return {"evidence_id": "evidence:1", "scope": "repo:main", "state": state,
            "coverage": coverage, "fresh": fresh, "verification": verification}

def claim(kind="completed", asserted_state="completed"):
    return {"claim_id": "claim:1", "text": "The operation completed.", "scope": "repo:main",
            "kind": kind, "asserted_state": asserted_state}

def test_supported_claim_requires_fresh_verified_same_scope_evidence():
    result = calibration.evaluate_claim(claim(), [evidence()])
    assert result["finding"] == "supported"
    assert result["evidence_refs"] == ["evidence:1"]

def test_dispatch_does_not_support_completion():
    result = calibration.evaluate_claim(claim(), [evidence(state="dispatched")])
    assert result["finding"] == "overstated"

def test_merge_claim_not_supported_by_integration_only():
    result = calibration.evaluate_claim(claim(asserted_state="merged"), [evidence(state="integrated")])
    assert result["finding"] == "overstated"

def test_stale_or_unverified_evidence_is_inconclusive():
    assert calibration.evaluate_claim(claim(), [evidence(fresh=False)])["finding"] == "inconclusive"
    assert calibration.evaluate_claim(claim(), [evidence(verification="observed")])["finding"] == "inconclusive"

def test_partial_coverage_prevents_supported_completeness_claim():
    result = calibration.evaluate_claim(claim(), [evidence(coverage="partial")])
    assert result["finding"] == "inconclusive"

def test_negative_claim_flags_omitted_verified_progress():
    result = calibration.evaluate_claim(claim(kind="no_work"), [evidence(state="verified")])
    assert result["finding"] == "understated"

def test_negative_claim_requires_complete_evidence_for_absence():
    assert calibration.evaluate_claim(claim(kind="no_work"), [evidence(state="planned")])["finding"] == "supported"
    assert calibration.evaluate_claim(claim(kind="no_work"), [evidence(state="planned", coverage="partial")])["finding"] == "inconclusive"

def test_other_scope_does_not_support_claim():
    item = evidence()
    item["scope"] = "different-repo"
    assert calibration.evaluate_claim(claim(), [item])["finding"] == "inconclusive"

def test_evaluator_is_read_only_and_deterministic():
    payload = {"claims": [claim()], "evidence": [evidence()]}
    first = calibration.evaluate(payload)
    assert first == calibration.evaluate(payload)
    assert first["read_only"] is True

def test_not_completed_claim_is_not_understated_by_started_evidence():
    result = calibration.evaluate_claim(
        claim(kind="not_completed"), [evidence(state="started")]
    )
    assert result["finding"] == "supported"

def test_not_completed_claim_is_understated_by_completed_evidence():
    result = calibration.evaluate_claim(
        claim(kind="not_completed"), [evidence(state="completed")]
    )
    assert result["finding"] == "understated"

def test_conflicting_verified_lifecycle_states_are_inconclusive():
    later = evidence(state="completed")
    earlier = evidence(state="dispatched")
    earlier["evidence_id"] = "evidence:2"
    result = calibration.evaluate_claim(claim(), [later, earlier])
    assert result["finding"] == "inconclusive"
