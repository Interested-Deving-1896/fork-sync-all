"""Tests for the provider-neutral CI Required evaluator."""
import importlib.util
from pathlib import Path

MODULE = Path(__file__).resolve().parents[1] / "scripts" / "ci-required-engine.py"
SPEC = importlib.util.spec_from_file_location("ci_required_engine", MODULE)
ENGINE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(ENGINE)


def test_pass_requires_every_required_check_on_exact_sha():
    result = ENGINE.evaluate_required_checks(
        "head123",
        ["build", "lint"],
        [
            {"source": "check_run", "name": "build", "head_sha": "head123",
             "status": "completed", "conclusion": "success"},
            {"source": "status", "name": "lint", "sha": "head123", "state": "success"},
        ],
        evaluated_at="2026-12-01T00:00:00Z",
    )
    assert result["overall"] == "passed"
    assert result["passed_count"] == 2


def test_stale_success_does_not_pass_new_head():
    result = ENGINE.evaluate_required_checks(
        "newhead",
        ["build"],
        [{"source": "check_run", "name": "build", "head_sha": "oldhead",
          "status": "completed", "conclusion": "success"}],
    )
    assert result["overall"] == "inconclusive"
    assert result["checks"][0]["state"] == "stale"


def test_missing_skipped_and_unknown_are_not_passes():
    records = [
        {"source": "check_run", "name": "skip", "head_sha": "head",
         "status": "completed", "conclusion": "skipped"},
        {"source": "check_run", "name": "unknown", "head_sha": "head",
         "status": "completed", "conclusion": "neutral"},
    ]
    result = ENGINE.evaluate_required_checks("head", ["missing", "skip", "unknown"], records)
    assert result["overall"] == "inconclusive"
    assert [item["state"] for item in result["checks"]] == ["missing", "skipped", "inconclusive"]


def test_failure_and_pending_are_distinct():
    failed = ENGINE.evaluate_required_checks(
        "head", ["build"],
        [{"source": "check_run", "name": "build", "head_sha": "head",
          "status": "completed", "conclusion": "failure"}],
    )
    pending = ENGINE.evaluate_required_checks(
        "head", ["build"],
        [{"source": "check_run", "name": "build", "head_sha": "head",
          "status": "in_progress", "conclusion": None}],
    )
    assert failed["overall"] == "failed"
    assert pending["overall"] == "pending"


def test_duplicate_matching_records_are_ambiguous():
    record = {"source": "status", "name": "lint", "sha": "head", "state": "success"}
    result = ENGINE.evaluate_required_checks("head", ["lint"], [record, record])
    assert result["overall"] == "inconclusive"
    assert result["checks"][0]["state"] == "ambiguous"


def test_empty_policy_is_inconclusive_and_invalid_sha_rejected():
    assert ENGINE.evaluate_required_checks("head", [], [])["overall"] == "inconclusive"
    try:
        ENGINE.evaluate_required_checks("", ["build"], [])
    except ValueError:
        pass
    else:
        raise AssertionError("empty SHA must be rejected")
