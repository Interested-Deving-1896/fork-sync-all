"""Offline tests for the #1410 Git Platform Tracking normalization component."""
import importlib.util
from datetime import datetime, timezone
from pathlib import Path

MODULE = Path(__file__).resolve().parents[1] / "scripts" / "live_platform_state.py"
spec = importlib.util.spec_from_file_location("live_platform_state", MODULE)
engine = importlib.util.module_from_spec(spec)
spec.loader.exec_module(engine)


def snapshot(**overrides):
    value = {
        "schema_version": "1.0",
        "provider": "github",
        "instance": "https://github.example.invalid",
        "observed_at": "2026-12-08T00:00:00Z",
        "access_state": "accessible",
        "coverage": {
            "complete": True,
            "pagination_complete": True,
            "resource_types": ["repository", "branch"],
        },
        "resources": [
            {"resource_type": "repository", "native_id": "repo-17",
             "attributes": {"name": "kernel", "archived": False}},
            {"resource_type": "branch", "native_id": "ref-29",
             "attributes": {"name": "main", "sha": "a" * 40}},
        ],
        "provenance": {"capture_id": "fixture-1", "source": "synthetic"},
    }
    value.update(overrides)
    return value


def desired(resources=None):
    return {"schema_version": "1.0", "resources": resources or [
        {"resource_type": "repository", "native_id": "repo-17",
         "attributes": {"name": "kernel", "archived": False}},
        {"resource_type": "branch", "native_id": "ref-29",
         "attributes": {"name": "main", "sha": "a" * 40}},
    ]}


def fixed_now():
    return datetime(2026, 12, 8, 1, 0, tzinfo=timezone.utc)


def test_normalization_preserves_provider_native_identity_and_digest():
    first = engine.normalize_snapshot(snapshot())
    second = engine.normalize_snapshot(snapshot())
    assert first["resources"][0]["native_id"] == "ref-29" or first["resources"][0]["native_id"] == "repo-17"
    assert first["snapshot_digest"] == second["snapshot_digest"]
    assert first["provider"] == "github"


def test_normalization_redacts_secret_fields_before_retention_and_digest():
    raw = snapshot(resources=[{
        "resource_type": "repository", "native_id": "repo-17",
        "attributes": {"name": "kernel", "access_token": "never-retain",
                       "nested": {"password": "never-retain-either"}},
    }])
    normalized = engine.normalize_snapshot(raw)
    rendered = engine.canonical_json(normalized)
    assert "never-retain" not in rendered
    assert "access_token" not in rendered
    assert "password" not in rendered


def test_matching_complete_fresh_snapshot_is_verified():
    result = engine.reconcile(engine.normalize_snapshot(snapshot()), desired(), fixed_now())
    assert [item["outcome"] for item in result["results"]] == ["verified", "verified"]
    assert result["execution_enabled"] is False
    assert result["mutation_enabled"] is False


def test_attribute_mismatch_and_absence_are_divergent():
    target = desired([
        {"resource_type": "repository", "native_id": "repo-17",
         "attributes": {"name": "renamed"}},
        {"resource_type": "branch", "native_id": "missing",
         "attributes": {"name": "stable"}},
    ])
    result = engine.reconcile(engine.normalize_snapshot(snapshot()), target, fixed_now())
    assert [item["outcome"] for item in result["results"]] == ["divergent", "divergent"]


def test_partial_or_unpaginated_observation_is_incomplete_not_divergent():
    raw = snapshot(coverage={"complete": False, "pagination_complete": False,
                             "resource_types": ["repository", "branch"]})
    result = engine.reconcile(engine.normalize_snapshot(raw), desired(), fixed_now())
    assert all(item["outcome"] == "incomplete" for item in result["results"])


def test_stale_observation_is_not_reported_as_current():
    raw = snapshot(observed_at="2026-12-01T00:00:00Z")
    result = engine.reconcile(engine.normalize_snapshot(raw), desired(), fixed_now())
    assert all(item["outcome"] == "stale" for item in result["results"])


def test_inaccessible_unknown_and_unsupported_are_distinct():
    targets = desired([
        {"resource_type": "repository", "native_id": "repo-17", "attributes": {}},
        {"resource_type": "deployment", "native_id": "dep-1", "supported": False},
    ])
    inaccessible = engine.normalize_snapshot(snapshot(access_state="inaccessible"))
    outcomes = engine.reconcile(inaccessible, targets, fixed_now())["results"]
    assert [x["outcome"] for x in outcomes] == ["inaccessible", "unsupported"]
    unknown = engine.normalize_snapshot(snapshot(access_state="unknown"))
    assert engine.reconcile(unknown, targets, fixed_now())["results"][0]["outcome"] == "unknown"


def test_future_timestamp_is_unknown():
    raw = snapshot(observed_at="2026-12-09T00:00:00Z")
    result = engine.reconcile(engine.normalize_snapshot(raw), desired(), fixed_now())
    assert all(item["outcome"] == "unknown" for item in result["results"])


def test_duplicate_native_identity_is_rejected():
    raw = snapshot(resources=[
        {"resource_type": "branch", "native_id": "same", "attributes": {}},
        {"resource_type": "branch", "native_id": "same", "attributes": {}},
    ])
    assert any("duplicate native resource identity" in error
               for error in engine.validate_snapshot(raw))


def test_incomplete_resource_type_coverage_is_not_assumed_absent():
    raw = snapshot(coverage={"complete": True, "pagination_complete": True,
                             "resource_types": ["repository"]})
    target = desired([{"resource_type": "branch", "native_id": "missing", "attributes": {}}])
    result = engine.reconcile(engine.normalize_snapshot(raw), target, fixed_now())
    assert result["results"][0]["outcome"] == "incomplete"
