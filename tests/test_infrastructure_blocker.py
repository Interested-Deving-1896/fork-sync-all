"""Tests for the offline FSA infrastructure blocker classifier."""
import importlib.util
from datetime import datetime, timezone
from pathlib import Path

MODULE = Path(__file__).resolve().parents[1] / "scripts" / "infrastructure_blocker.py"
spec = importlib.util.spec_from_file_location("infrastructure_blocker", MODULE)
ib = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ib)

AS_OF = datetime(2026, 11, 30, 12, 0, tzinfo=timezone.utc)


def snapshot(*items):
    return {
        "schema_version": "1.0",
        "inventory_completeness": "complete",
        "sources_scanned": ["runner-observer"],
        "observations": list(items),
    }

def observation(**overrides):
    value = {
        "operation_id": "fsa-op-test-0001",
        "source": "runner-observer",
        "category": "runner_capacity",
        "status": "blocked",
        "scope": "workflow/build-linux",
        "observed_at": "2026-11-30T11:55:00Z",
        "completeness": "complete",
        "evidence_refs": ["evidence:runner-1"],
        "reason": "No compatible runner capacity is available.",
    }
    value.update(overrides)
    return value


def test_explicit_fresh_blocker_is_reported_with_resume_condition():
    report = ib.evaluate(snapshot(observation()), as_of=AS_OF)
    finding = report["findings"][0]
    assert finding["disposition"] == "blocked"
    assert finding["severity"] == "high"
    assert finding["evidence_refs"] == ["evidence:runner-1"]
    assert "fresh, complete" in finding["resume_condition"]
    assert report["safe_to_resume"] is False
    assert report["summary"]["blocked"] == 1


def test_degraded_and_clear_are_distinct():
    degraded = ib.evaluate(snapshot(observation(status="degraded")), as_of=AS_OF)
    clear = ib.evaluate(snapshot(observation(status="clear")), as_of=AS_OF)
    assert degraded["findings"][0]["disposition"] == "degraded"
    assert clear["findings"][0]["disposition"] == "clear"
    assert clear["safe_to_resume"] is True


def test_stale_or_partial_observation_is_inconclusive_not_clear():
    stale = ib.evaluate(
        snapshot(observation(status="clear", observed_at="2026-11-30T10:00:00Z")),
        as_of=AS_OF, max_age_seconds=3600,
    )
    partial = ib.evaluate(
        snapshot(observation(status="clear", completeness="partial")),
        as_of=AS_OF,
    )
    assert stale["findings"][0]["disposition"] == "inconclusive"
    assert partial["findings"][0]["disposition"] == "inconclusive"
    assert stale["safe_to_resume"] is False
    assert partial["safe_to_resume"] is False


def test_unknown_status_never_becomes_healthy():
    report = ib.evaluate(snapshot(observation(status="unknown")), as_of=AS_OF)
    assert report["findings"][0]["disposition"] == "inconclusive"
    assert report["safe_to_resume"] is False


def test_empty_inventory_does_not_claim_safe_to_resume():
    report = ib.evaluate(snapshot(), as_of=AS_OF)
    assert report["findings"] == []
    assert report["safe_to_resume"] is False


def test_partial_inventory_cannot_claim_safe_to_resume_even_when_observation_is_clear():
    data = snapshot(observation(status="clear"))
    data["inventory_completeness"] = "partial"
    report = ib.evaluate(data, as_of=AS_OF)
    assert report["findings"][0]["disposition"] == "clear"
    assert report["safe_to_resume"] is False


def test_future_dated_observation_is_inconclusive():
    report = ib.evaluate(
        snapshot(observation(status="clear", observed_at="2026-11-30T12:05:00Z")),
        as_of=AS_OF,
    )
    assert report["findings"][0]["disposition"] == "inconclusive"
    assert report["findings"][0]["fresh"] is False


def test_blocker_identity_and_report_are_deterministic():
    data = snapshot(observation())
    first = ib.evaluate(data, as_of=AS_OF)
    second = ib.evaluate(data, as_of=AS_OF)
    assert first == second
    assert first["findings"][0]["blocker_id"] == second["findings"][0]["blocker_id"]


def test_secret_bearing_fields_are_rejected_recursively():
    data = snapshot(observation(metadata={"api_token": "never-retain"}))
    try:
        ib.evaluate(data, as_of=AS_OF)
    except ValueError as exc:
        assert "secret-like field" in str(exc)
    else:
        raise AssertionError("secret-bearing observation was accepted")


def test_invalid_category_and_timestamp_fail_closed():
    invalid = observation(category="network", observed_at="not-a-time", status="clear")
    report = ib.evaluate(snapshot(invalid), as_of=AS_OF)
    assert report["findings"][0]["disposition"] == "inconclusive"
    invalid["category"] = "not-a-category"
    try:
        ib.evaluate(snapshot(invalid), as_of=AS_OF)
    except ValueError as exc:
        assert "category is unsupported" in str(exc)
    else:
        raise AssertionError("unsupported category was accepted")


def test_severity_is_not_allowed_to_upgrade_a_finding():
    report = ib.evaluate(snapshot(observation(status="clear", severity="critical")), as_of=AS_OF)
    assert report["findings"][0]["disposition"] == "clear"
    assert report["findings"][0]["severity"] == "none"

def test_conflicting_claims_for_same_scope_are_inconclusive():
    clear = observation(status="clear")
    blocked = observation(status="blocked", reason="A contradictory source claim.")
    report = ib.evaluate(snapshot(clear, blocked), as_of=AS_OF)
    assert len(report["findings"]) == 2
    assert all(row["disposition"] == "inconclusive" for row in report["findings"])
    assert all("Conflicting status claims" in row["reason"] for row in report["findings"])
    assert report["safe_to_resume"] is False


def test_non_object_snapshot_is_rejected_cleanly():
    try:
        ib.evaluate([], as_of=AS_OF)
    except ValueError as exc:
        assert "snapshot must be an object" in str(exc)
    else:
        raise AssertionError("non-object snapshot was accepted")


def test_unknown_top_level_and_observation_fields_are_rejected():
    data = snapshot(observation(unreviewed_metadata="not-in-schema"))
    try:
        ib.evaluate(data, as_of=AS_OF)
    except ValueError as exc:
        assert "unsupported field" in str(exc)
    else:
        raise AssertionError("unknown observation field was accepted")

    data = snapshot(observation())
    data["unreviewed_metadata"] = "not-in-schema"
    try:
        ib.evaluate(data, as_of=AS_OF)
    except ValueError as exc:
        assert "unsupported top-level field" in str(exc)
    else:
        raise AssertionError("unknown top-level field was accepted")


def test_optional_operation_id_must_be_a_non_empty_string_when_present():
    for value in (7, "", "   ", None):
        data = snapshot(observation(operation_id=value))
        try:
            ib.evaluate(data, as_of=AS_OF)
        except ValueError as exc:
            assert "operation_id" in str(exc)
        else:
            raise AssertionError("invalid operation_id was accepted")

    data = snapshot(observation())
    del data["observations"][0]["operation_id"]
    assert ib.evaluate(data, as_of=AS_OF)["findings"][0]["disposition"] == "blocked"


def test_duplicate_sources_and_evidence_refs_are_rejected():
    data = snapshot(observation())
    data["sources_scanned"] = ["runner-observer", "runner-observer"]
    try:
        ib.evaluate(data, as_of=AS_OF)
    except ValueError as exc:
        assert "sources_scanned entries must be unique" in str(exc)
    else:
        raise AssertionError("duplicate sources_scanned entries were accepted")

    data = snapshot(observation(evidence_refs=["evidence:1", "evidence:1"]))
    try:
        ib.evaluate(data, as_of=AS_OF)
    except ValueError as exc:
        assert "evidence_refs entries must be unique" in str(exc)
    else:
        raise AssertionError("duplicate evidence_refs entries were accepted")


def test_wrong_json_types_are_rejected_as_validation_errors():
    cases = [
        ({"inventory_completeness": []}, "inventory_completeness"),
        ({"observations": [observation(category=[])]}, "category is unsupported"),
        ({"observations": [observation(status={})]}, "status is unsupported"),
        ({"observations": [observation(completeness=[])]}, "completeness is unsupported"),
        ({"observations": [observation(severity=[])]}, "severity is unsupported"),
    ]
    for override, expected in cases:
        data = snapshot(observation())
        if "observations" in override:
            data["observations"] = override["observations"]
        else:
            data.update(override)
        try:
            ib.evaluate(data, as_of=AS_OF)
        except ValueError as exc:
            assert expected in str(exc)
        else:
            raise AssertionError(f"malformed value for {expected} was accepted")
