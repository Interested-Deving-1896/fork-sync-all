"""Offline deterministic tests for the Agnostic Verified Current State core."""
import importlib.util
from pathlib import Path

MODULE = Path(__file__).resolve().parents[1] / "scripts" / "verified_current_state.py"
SPEC = importlib.util.spec_from_file_location("verified_current_state", MODULE)
CORE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(CORE)

NOW = "2026-12-07T12:00:00Z"


def request():
    return {
        "resource": {
            "provider": "fixture",
            "resource_type": "repository_ref",
            "resource_id": "repo:example",
            "scope": "refs/heads/main",
        },
        "expected_state": {"revision": "abc123", "protected": True},
        "last_verified_state": {"revision": "abc123", "protected": True},
    }


def observation(**overrides):
    value = {
        "supported": True,
        "accessible": True,
        "observed_at": "2026-12-07T11:59:00Z",
        "source_revision": "abc123",
        "observed_state": {"revision": "abc123", "protected": True},
        "exact_revision_match": True,
        "coverage_complete": True,
        "coverage_scope": "refs/heads/main",
        "evidence_refs": ["evidence:fixture:1"],
        "postconditions": [{
            "name": "expected-ref-and-protection",
            "satisfied": True,
            "independently_verified": True,
            "evidence_ref": "evidence:fixture:postcondition:1",
        }],
        "limitations": [],
    }
    value.update(overrides)
    return value


def evaluate(obs=None, req=None, policy=None):
    return CORE.evaluate(req or request(), obs, policy or {"max_age_seconds": 3600}, NOW)


def test_verified_current_requires_fresh_complete_exact_independent_evidence():
    assert evaluate(observation())["result"] == "verified_current"


def test_missing_observation_is_not_observed():
    assert evaluate(None)["result"] == "not_observed"


def test_unsupported_and_inaccessible_are_distinct():
    assert evaluate(observation(supported=False))["result"] == "unsupported"
    assert evaluate(observation(accessible=False))["result"] == "inaccessible"


def test_conflicting_observations_fail_closed():
    assert evaluate(observation(conflicting=True))["result"] == "conflicting"


def test_invalid_or_missing_timestamp_is_unknown():
    assert evaluate(observation(observed_at="not-a-time"))["result"] == "unknown"


def test_stale_observation_does_not_pass():
    assert evaluate(observation(observed_at="2026-12-07T10:00:00Z"))["result"] == "stale"


def test_future_observation_is_inconclusive():
    assert evaluate(observation(observed_at="2026-12-07T12:01:00Z"))["result"] == "inconclusive"


def test_partial_coverage_does_not_pass():
    assert evaluate(observation(coverage_complete=False))["result"] == "partial"


def test_revision_mismatch_is_inconclusive():
    assert evaluate(observation(exact_revision_match=False))["result"] == "inconclusive"


def test_missing_evidence_is_inconclusive():
    assert evaluate(observation(evidence_refs=[]))["result"] == "inconclusive"


def test_verified_drift_requires_authoritative_fresh_complete_observation():
    changed = {"revision": "def456", "protected": True}
    assert evaluate(observation(observed_state=changed))["result"] == "verified_drift"


def test_missing_independent_postconditions_prevents_current_pass():
    assert evaluate(observation(postconditions=[]))["result"] == "inconclusive"


def test_self_reported_postcondition_is_not_independent():
    check = {"satisfied": True, "independently_verified": False,
             "evidence_ref": "evidence:fixture:1"}
    assert evaluate(observation(postconditions=[check]))["result"] == "inconclusive"


def test_postcondition_without_evidence_is_not_accepted():
    check = {"satisfied": True, "independently_verified": True}
    assert evaluate(observation(postconditions=[check]))["result"] == "inconclusive"


def test_identical_inputs_are_deterministic():
    first = evaluate(observation())
    second = evaluate(observation())
    assert first == second


def test_snapshot_preserves_last_verified_state_separately():
    snapshot = evaluate(observation())
    assert snapshot["expected_state"] == request()["expected_state"]
    assert snapshot["observed_state"] == observation()["observed_state"]
    assert snapshot["last_verified_state"] == request()["last_verified_state"]


def test_policy_and_resource_validation_fail_closed():
    try:
        CORE.evaluate(request(), observation(), {"max_age_seconds": -1}, NOW)
    except ValueError:
        pass
    else:
        raise AssertionError("negative freshness policy accepted")
    bad = request()
    del bad["resource"]["scope"]
    try:
        CORE.evaluate(bad, observation(), {"max_age_seconds": 10}, NOW)
    except ValueError:
        pass
    else:
        raise AssertionError("incomplete resource identity accepted")
