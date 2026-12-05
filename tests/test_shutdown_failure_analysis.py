"""Shutdown failure analyzer tests."""
import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from shutdown_failure_analysis import analyze_shutdown

def fixture(signal="cancel_failed", **overrides):
    value = {
        "contract_version": "1.0.0", "failure_id": "shutdown-1", "operation_id": "op-1",
        "boundary": "shutdown", "stage": "finalization",
        "subject": {"kind": "workflow", "identity": "owner/repo/run/123"},
        "provider": "github", "native_status": "cancelled", "signal": signal,
        "observed_at": "2026-12-05T10:00:00Z", "collected_at": "2026-12-05T10:01:00Z",
        "freshness": "fresh", "completeness": "complete",
        "provenance": {"source": "fixture", "collector": "test", "collector_version": "1"},
        "evidence_refs": ["fixture://shutdown/1"],
    }
    value.update(overrides)
    return value

def test_cancel_failure_is_distinct_from_termination():
    report = analyze_shutdown([fixture()])
    assert report["findings"][0]["classification"] == "cancellation_failure"

def test_termination_unconfirmed_is_not_success():
    report = analyze_shutdown([fixture(signal="termination_unconfirmed")])
    assert report["findings"][0]["classification"] == "termination_unconfirmed"

def test_cleanup_failure_is_not_successful_finalization():
    report = analyze_shutdown([fixture(signal="cleanup_failed")])
    assert report["findings"][0]["classification"] == "cleanup_failure"

def test_verified_cleanup_is_progress_not_failure():
    report = analyze_shutdown([fixture(signal="cleanup_verified")])
    assert report["findings"][0]["classification"] == "progress"
