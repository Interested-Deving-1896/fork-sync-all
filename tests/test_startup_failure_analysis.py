"""Startup failure analyzer tests."""
import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from startup_failure_analysis import analyze_startup

def fixture(signal="dispatch_rejected", **overrides):
    value = {
        "contract_version": "1.0.0", "failure_id": "startup-1", "operation_id": "op-1",
        "boundary": "startup", "stage": "provider_initialization",
        "subject": {"kind": "workflow", "identity": "owner/repo/workflow.yml"},
        "provider": "github", "native_status": "startup_failure", "signal": signal,
        "observed_at": "2026-12-05T10:00:00Z", "collected_at": "2026-12-05T10:01:00Z",
        "freshness": "fresh", "completeness": "complete",
        "provenance": {"source": "fixture", "collector": "test", "collector_version": "1"},
        "evidence_refs": ["fixture://startup/1"],
    }
    value.update(overrides)
    return value

def test_provider_rejection_is_classified_as_startup_failure():
    report = analyze_startup([fixture()])
    assert report["findings"][0]["classification"] == "provider_startup_rejection"

def test_execution_started_is_progress_not_startup_failure():
    report = analyze_startup([fixture(signal="execution_started")])
    assert report["findings"][0]["classification"] == "progress"
    assert report["findings"][0]["analysis_status"] == "lifecycle_progress_observed"

def test_configuration_failure_is_distinct():
    report = analyze_startup([fixture(signal="configuration_invalid")])
    assert report["findings"][0]["classification"] == "configuration_failure"
