"""Shared failure-lifecycle contract tests."""
import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from failure_lifecycle import analyze, validate_observation

def observation(**overrides):
    value = {
        "contract_version": "1.0.0", "failure_id": "failure-1", "operation_id": "operation-1",
        "boundary": "startup", "stage": "runner_initialization",
        "subject": {"kind": "runner", "identity": "runner/123"},
        "provider": "github", "native_status": "startup_failure", "native_code": None,
        "signal": "runner_unavailable", "observed_at": "2026-12-05T10:00:00Z",
        "collected_at": "2026-12-05T10:01:00Z", "freshness": "fresh",
        "completeness": "complete",
        "provenance": {"source": "provider-api", "collector": "fixture", "collector_version": "1.0"},
        "evidence_refs": ["https://example.invalid/evidence/1"],
    }
    value.update(overrides)
    return value

def test_valid_observation_passes_contract():
    assert validate_observation(observation()) == []

def test_unknown_or_stale_evidence_is_inconclusive():
    result = analyze([observation(freshness="stale")], "startup", {"runner_unavailable": "runner_failure"})
    assert result["findings"][0]["analysis_status"] == "inconclusive"
    assert result["analysis_status"] == "inconclusive"

def test_partial_evidence_never_becomes_failure_classification():
    result = analyze([observation(completeness="partial")], "startup", {"runner_unavailable": "runner_failure"})
    assert result["findings"][0]["classification"] == "unknown"

def test_duplicate_failure_ids_are_reported_and_not_double_counted():
    result = analyze([observation(), observation()], "startup", {"runner_unavailable": "runner_failure"})
    assert result["duplicate_failure_ids"] == ["failure-1"]
    assert len(result["findings"]) == 1

def test_conflicting_duplicate_ids_make_analysis_inconclusive():
    second = observation(native_status="different_status")
    result = analyze([observation(), second], "startup", {"runner_unavailable": "runner_failure"})
    assert result["analysis_status"] == "inconclusive"
    assert any("conflicting duplicate" in e for row in result["invalid_observations"] for e in row["errors"])

def test_malformed_enum_types_do_not_crash_validator():
    broken = observation(boundary=[], signal={}, freshness=[], completeness={})
    assert validate_observation(broken)

def test_unknown_fields_are_rejected():
    assert any("unknown fields" in e for e in validate_observation(observation(unexpected="value")))

def test_wrong_boundary_is_not_consumed():
    result = analyze([observation(boundary="shutdown")], "startup", {"runner_unavailable": "runner_failure"})
    assert result["findings"] == []

def test_temporal_association_never_claims_causation():
    result = analyze([observation()], "startup", {"runner_unavailable": "runner_failure"})
    assert result["findings"][0]["causation_established"] is False

def test_malformed_input_is_reported_without_crashing():
    result = analyze([{"failure_id": "broken"}], "startup", {"runner_unavailable": "runner_failure"})
    assert result["invalid_observations"]
    assert result["analysis_status"] == "inconclusive"

def test_offset_aware_timestamps_are_required():
    assert any("offset-aware" in e for e in validate_observation(observation(observed_at="2026-12-05T10:00:00")))
