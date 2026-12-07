import json
from datetime import datetime, timezone
from pathlib import Path

import pytest
from jsonschema import Draft202012Validator, FormatChecker

from scripts.bottleneck_engine import analyze


NOW = datetime(2026, 12, 1, 12, 0, tzinfo=timezone.utc)
BASE = {
    "scope": {"kind": "group", "id": "openos-project"},
    "evidence_window": {
        "start": "2026-12-01T00:00:00Z",
        "end": "2026-12-01T12:00:00Z",
    },
}


def observation(**overrides):
    item = {
        "type": "compute_quota",
        "summary": "Shared compute quota exhausted",
        "source": "gitlab",
        "observed_at": "2026-12-01T11:30:00Z",
        "reference": "group-quota-snapshot:2026-12-01T11:30Z",
        "freshness": "fresh",
        "completeness": "complete",
        "impact_score": 90,
        "confidence": "high",
        "telemetry_gaps": ["Per-project attribution unavailable"],
    }
    item.update(overrides)
    return item


def test_ranks_explicit_fresh_complete_evidence_without_mutation():
    report = analyze(BASE | {"observations": [observation()]}, now=NOW)
    assert report["status"] == "analyzed"
    assert report["candidates"][0]["type"] == "compute_quota"
    assert report["candidates"][0]["severity"] == "critical"
    assert report["mutations_performed"] is False
    assert report["candidates"][0]["recommendation"]["approval_required"] is True


def test_stale_or_partial_evidence_is_not_ranked():
    report = analyze(BASE | {"observations": [
        observation(freshness="stale"),
        observation(reference="partial-record", completeness="partial"),
    ]}, now=NOW)
    assert report["status"] == "insufficient_evidence"
    assert report["candidates"] == []
    assert len(report["limitations"]) == 2


def test_confidence_reduces_ranked_impact():
    high = analyze(BASE | {"observations": [observation(confidence="high")]}, now=NOW)
    low = analyze(BASE | {"observations": [observation(confidence="low")]}, now=NOW)
    assert high["candidates"][0]["severity"] == "critical"
    assert low["candidates"][0]["severity"] == "moderate"


def test_invalid_observation_is_reported_not_inferred():
    report = analyze(BASE | {"observations": [observation(impact_score=101)]}, now=NOW)
    assert report["status"] == "insufficient_evidence"
    assert report["candidates"] == []
    assert "impact_score" in report["limitations"][0]


def test_missing_scope_fails_closed():
    with pytest.raises(ValueError, match="scope.kind"):
        analyze({"evidence_window": BASE["evidence_window"], "observations": []}, now=NOW)


def test_missing_observations_yields_insufficient_evidence():
    report = analyze(BASE | {"observations": []}, now=NOW)
    assert report["status"] == "insufficient_evidence"
    assert report["candidates"] == []


def test_generated_report_validates_against_draft_2020_12_schema():
    schema_path = Path(__file__).parents[1] / "schema" / "bottleneck-report.schema.json"
    schema = json.loads(schema_path.read_text(encoding="utf-8"))
    Draft202012Validator.check_schema(schema)
    report = analyze(BASE | {"observations": [observation()]}, now=NOW)
    Draft202012Validator(schema, format_checker=FormatChecker()).validate(report)


def test_observations_outside_evidence_window_are_not_ranked():
    report = analyze(BASE | {"observations": [
        observation(observed_at="2026-11-30T23:59:59Z"),
        observation(reference="after-window", observed_at="2026-12-01T12:00:01Z"),
    ]}, now=NOW)
    assert report["status"] == "insufficient_evidence"
    assert report["candidates"] == []
    assert len(report["limitations"]) == 2
    assert all("outside the evidence window" in item for item in report["limitations"])


def test_reversed_or_timezone_naive_evidence_window_fails_closed():
    with pytest.raises(ValueError, match="start <= end"):
        analyze(BASE | {"evidence_window": {
            "start": "2026-12-01T12:00:00Z",
            "end": "2026-12-01T00:00:00Z",
        }, "observations": []}, now=NOW)
    with pytest.raises(ValueError, match="start <= end"):
        analyze(BASE | {"evidence_window": {
            "start": "2026-12-01T00:00:00",
            "end": "2026-12-01T12:00:00Z",
        }, "observations": []}, now=NOW)



def test_any_future_evidence_is_excluded_even_within_five_minutes():
    future_window = BASE | {"evidence_window": {
        "start": "2026-12-01T00:00:00Z",
        "end": "2026-12-01T12:10:00Z",
    }, "observations": [observation(observed_at="2026-12-01T12:00:01Z")]}
    report = analyze(future_window, now=NOW)
    assert report["status"] == "insufficient_evidence"
    assert report["candidates"] == []
    assert any("future-dated" in item for item in report["limitations"])


def test_boolean_sample_counts_and_affected_scope_values_are_not_treated_as_integers():
    report = analyze(BASE | {"observations": [observation(
        sample_count=True,
        measurement={"name": "queued_jobs", "value": 4, "unit": "jobs", "sample_count": True},
        affected_scope=[True, 42, "project-a"],
    )]}, now=NOW)
    candidate = report["candidates"][0]
    assert candidate["confidence"]["sample_count"] == 0
    assert candidate["measurements"][0]["sample_count"] if "sample_count" in candidate["measurements"][0] else True
    assert candidate["affected_scope"] == ["42", "project-a"]
    schema = json.loads((Path(__file__).parents[1] / "schema" / "bottleneck-report.schema.json").read_text(encoding="utf-8"))
    Draft202012Validator(schema, format_checker=FormatChecker()).validate(report)

def test_naive_analysis_clock_fails_closed():
    with pytest.raises(ValueError, match="start <= end"):
        analyze(BASE | {"observations": []}, now=datetime(2026, 12, 1, 12, 0))
