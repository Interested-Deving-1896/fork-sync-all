import importlib.util
from datetime import datetime, timezone
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts/infrastructure_blocker_adapters.py"


def load_module():
    spec = importlib.util.spec_from_file_location("infrastructure_blocker_adapters", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def capacity(**overrides):
    value = {
        "platform": "github",
        "scope": "Example",
        "source": "fake-provider",
        "observed_at": "2026-11-30T12:00:00Z",
        "total": 20,
        "running": 10,
        "queued": 0,
        "confidence": "high",
        "repository_failures": 0,
    }
    value.update(overrides)
    return value


AS_OF = datetime(2026, 11, 30, 12, 5, tzinfo=timezone.utc)


@pytest.mark.parametrize(
    ("snapshot", "status"),
    [
        (capacity(running=20), "blocked"),
        (capacity(queued=2), "degraded"),
        (capacity(), "clear"),
    ],
)
def test_complete_fake_provider_observations_are_classified(snapshot, status):
    result = load_module().adapt_capacity_snapshot(snapshot, as_of=AS_OF)
    observation = result["observations"][0]
    assert observation["status"] == status
    assert observation["completeness"] == "complete"
    assert result["inventory_completeness"] == "complete"
    assert result["sources_scanned"] == [observation["source"]]


@pytest.mark.parametrize(
    "snapshot",
    [
        capacity(confidence="medium"),
        capacity(repository_failures=1),
        capacity(observed_at="2026-11-30T10:00:00Z"),
        capacity(observed_at="2026-11-30T13:00:00Z"),
        capacity(total=None),
    ],
)
def test_incomplete_or_stale_evidence_never_becomes_clear(snapshot):
    result = load_module().adapt_capacity_snapshot(snapshot, as_of=AS_OF)
    assert result["observations"][0]["status"] == "unknown"
    assert result["observations"][0]["completeness"] == "partial"
    assert result["inventory_completeness"] == "partial"


def test_operation_correlation_and_deterministic_evidence_reference():
    module = load_module()
    first = module.adapt_capacity_snapshot(capacity(), operation_id="fsa-op-123", as_of=AS_OF)
    second = module.adapt_capacity_snapshot(capacity(), operation_id="fsa-op-123", as_of=AS_OF)
    assert first == second
    assert first["observations"][0]["operation_id"] == "fsa-op-123"
    assert first["observations"][0]["evidence_refs"] == second["observations"][0]["evidence_refs"]


@pytest.mark.parametrize(
    ("snapshot", "kwargs"),
    [
        ([], {}),
        (capacity(running=-1), {}),
        (capacity(queued=True), {}),
        (capacity(source=None), {}),
        (capacity(scope=""), {}),
        (capacity(), {"operation_id": ""}),
        (capacity(), {"max_age_seconds": -1}),
    ],
)
def test_malformed_input_fails_closed(snapshot, kwargs):
    with pytest.raises(ValueError):
        load_module().adapt_capacity_snapshot(snapshot, as_of=AS_OF, **kwargs)
