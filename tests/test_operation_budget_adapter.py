import importlib.util
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location(
    "operation_budget_adapter", ROOT / "scripts" / "operation_budget_adapter.py"
)
adapter = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(adapter)


def state(available=100, mode="ready", observed_at=None):
    return {
        "version": 1,
        "provider": "ona",
        "unit": "ocu",
        "mode": mode,
        "observation": {
            "available_units": available,
            "observed_at": observed_at or datetime.now(timezone.utc).isoformat(),
            "source": "test-fixture",
        },
    }


def test_budget_adapter_uses_canonical_governor_and_is_read_only():
    before = state()
    result = adapter.evaluate_budget_check({
        "provider": "ona", "state": before, "task": "quick-question"
    })
    assert result["allowed"] is True
    assert result["authority"] == {
        "read_only": True,
        "state_mutated": False,
        "provider_observed": False,
        "agent_control_performed": False,
        "canonical_governor": "scripts/agent-budget-governor.py",
    }
    assert before["observation"]["available_units"] == 100


def test_missing_or_stale_budget_state_fails_closed():
    missing = adapter.evaluate_budget_check({"provider": "ona", "state": None})
    stale = adapter.evaluate_budget_check({
        "provider": "ona",
        "state": state(observed_at="2020-01-01T00:00:00+00:00"),
    })
    assert missing["allowed"] is False
    assert missing["reason"] == "unknown-observation"
    assert stale["allowed"] is False
    assert stale["reason"] == "stale-observation"


def test_insufficient_budget_denies_requested_task():
    result = adapter.evaluate_budget_check({
        "provider": "ona", "state": state(available=15), "task": "end-to-end-update"
    })
    assert result["allowed"] is False
    assert result["reason"] == "below-pause-threshold"


def test_unknown_provider_and_invalid_state_are_rejected():
    try:
        adapter.evaluate_budget_check({"provider": "not-configured", "state": None})
    except ValueError as exc:
        assert "not configured" in str(exc)
    else:
        raise AssertionError("unknown provider must be rejected")

    try:
        adapter.evaluate_budget_check({"provider": "ona", "state": {"version": 99}})
    except ValueError as exc:
        assert "state version" in str(exc)
    else:
        raise AssertionError("invalid state must be rejected")
