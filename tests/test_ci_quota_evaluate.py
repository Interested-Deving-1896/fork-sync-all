import importlib.util
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts/ci-quota-evaluate.py"
FIXTURE = ROOT / "tests/fixtures/ci-quota/request-ready.json"


def load_module():
    spec = importlib.util.spec_from_file_location("ci_quota_evaluate", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


@pytest.fixture()
def evaluator():
    return load_module()


def request_data():
    return json.loads(FIXTURE.read_text(encoding="utf-8"))


NOW = datetime(2026, 12, 21, 12, 5, tzinfo=timezone.utc)


def test_fixture_evaluates_fresh_github_budget_as_ready(evaluator):
    result = evaluator.evaluate(request_data(), NOW)
    assert result["status"] == "ready"
    assert result["dispatch_authorized"] is False
    assert result["authorization"] == "not-evaluated"


def test_unknown_gitlab_minutes_are_not_treated_as_zero_or_ready(evaluator):
    data = request_data()
    data["requirements"].append({
        "resource_class": "ci_execution",
        "resource_name": "shared-runner-minutes",
        "scope_type": "group",
        "scope_id": "fixture-group",
        "unit": "minutes",
        "minimum_remaining": 1,
        "max_age_seconds": 900,
    })
    result = evaluator.evaluate(data, NOW)
    assert result["status"] == "unknown"
    decision = result["decisions"][1]
    assert decision["status"] == "unknown"
    assert decision["remaining"] is None


def test_resource_scope_and_unit_must_match(evaluator):
    data = request_data()
    data["requirements"][0]["scope_id"] = "different-account"
    result = evaluator.evaluate(data, NOW)
    assert result["status"] == "unknown"
    assert "no observation matches" in result["decisions"][0]["reason"]


def test_stale_observation_fails_closed(evaluator):
    data = request_data()
    result = evaluator.evaluate(data, datetime(2026, 12, 21, 13, 0, tzinfo=timezone.utc))
    assert result["status"] == "stale"


def test_exhausted_budget_is_unavailable(evaluator):
    data = request_data()
    data["observations"][0]["status"] = "exhausted"
    result = evaluator.evaluate(data, NOW)
    assert result["status"] == "unavailable"


def test_warning_floor_is_constrained(evaluator):
    data = request_data()
    data["requirements"][0]["warning_remaining"] = 4000
    result = evaluator.evaluate(data, NOW)
    assert result["status"] == "constrained"


def test_missing_remaining_is_never_inferred(evaluator):
    data = request_data()
    data["observations"][0]["remaining"] = None
    result = evaluator.evaluate(data, NOW)
    assert result["status"] == "unknown"


def test_duplicate_observation_ids_rejected(evaluator):
    data = request_data()
    data["observations"].append(dict(data["observations"][0]))
    with pytest.raises(evaluator.EvaluationError, match="duplicate observation_id"):
        evaluator.evaluate(data, NOW)


def test_timezone_naive_timestamp_rejected(evaluator):
    data = request_data()
    data["observations"][0]["observed_at"] = "2026-12-21T12:00:00"
    with pytest.raises(evaluator.EvaluationError, match="include a timezone"):
        evaluator.evaluate(data, NOW)


def test_malformed_requirement_rejected(evaluator):
    data = request_data()
    data["requirements"][0]["unit"] = ""
    with pytest.raises(evaluator.EvaluationError, match="identify resource"):
        evaluator.evaluate(data, NOW)
