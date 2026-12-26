import importlib.util
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("platform_health_engine", ROOT / "scripts/platform-health-engine.py")
engine = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(engine)
NOW = datetime(2026, 12, 23, 12, 0, tzinfo=timezone.utc)

def obs(source="github-status", status="operational", region=None, age=0):
    item = {"provider":"github","component":"api","source":source,"status":status,
            "observed_at":(NOW.timestamp() - age)}
    from datetime import timedelta
    item["observed_at"] = (NOW - timedelta(seconds=age)).isoformat()
    if region:
        item["region"] = region
    return item

def test_official_degradation_defers_nonurgent_writes():
    result = engine.evaluate({"schema_version":1,"observations":[obs(status="degraded")]}, NOW)
    assert result["mode"] == "defer_nonurgent_writes"
    assert result["allow_local_offline_work"] is True
    assert result["allow_nonurgent_provider_writes"] is False
    assert result["allow_high_impact_operations"] is False

def test_downdetector_crowd_report_never_overrides_official_operational():
    result = engine.evaluate({"schema_version":1,"observations":[obs(), obs("downdetector","major_outage","ca")]}, NOW)
    assert result["mode"] == "normal"
    assert result["crowd_degraded_count"] == 1
    assert result["observations"][1]["region"] == "ca"

def test_downdetector_only_is_unknown_not_outage_or_healthy():
    result = engine.evaluate({"schema_version":1,"observations":[obs("downdetector","major_outage")]}, NOW)
    assert result["mode"] == "unknown"
    assert result["allow_nonurgent_provider_writes"] is False

def test_stale_official_observation_fails_closed():
    result = engine.evaluate({"schema_version":1,"max_age_seconds":60,"observations":[obs(age=61)]}, NOW)
    assert result["mode"] == "unknown"
    assert result["observations"][0]["status"] == "unknown"
    assert result["observations"][0]["fresh"] is False

def test_conflicting_official_observations_are_cautious():
    result = engine.evaluate({"schema_version":1,"observations":[obs(status="major_outage"),obs(status="operational")]}, NOW)
    assert result["mode"] == "cautious"
    assert result["conflicting_official_observations"] is True

def test_secondary_aggregator_is_visible_but_not_authoritative():
    result = engine.evaluate({"schema_version":1,"observations":[obs(),obs("statusgator","degraded")]}, NOW)
    assert result["mode"] == "normal"
    assert result["secondary_degraded_count"] == 1

def test_rejects_timezone_naive_timestamp():
    item = obs()
    item["observed_at"] = "2026-12-23T12:00:00"
    try:
        engine.evaluate({"schema_version":1,"observations":[item]}, NOW)
    except ValueError as exc:
        assert "timezone" in str(exc)
    else:
        raise AssertionError("timezone-naive timestamp accepted")

def test_high_impact_operations_never_allowed():
    for status in ("operational","degraded","unknown"):
        result = engine.evaluate({"schema_version":1,"observations":[obs(status=status)]}, NOW)
        assert result["allow_high_impact_operations"] is False

def test_fresh_official_unknown_does_not_become_healthy():
    result = engine.evaluate({"schema_version":1,"observations":[obs(status="unknown")]}, NOW)
    assert result["mode"] == "unknown"
    assert result["reason"] == "official-status-unknown"
    assert result["allow_nonurgent_provider_writes"] is False
