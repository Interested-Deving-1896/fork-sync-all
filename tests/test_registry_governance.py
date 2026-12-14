"""Offline ARIE/ARME governance tests; all inputs are fixtures, never live providers."""
import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("registry_governance", ROOT / "scripts" / "registry_governance.py")
assert SPEC and SPEC.loader
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)

def declaration(**overrides):
    value = {
        "id": "registry.primary",
        "owner": "FSA",
        "provider": "fixture",
        "authority": "source_of_truth",
        "schema_version": "1",
        "revision": "rev-a",
        "lifecycle": "available",
        "credential_ref": "secret://fsa/registry/primary",
    }
    value.update(overrides)
    return value

def snapshot(source="provider.one", revision="r1", records=None, **overrides):
    value = {
        "source_id": source,
        "source_revision": revision,
        "schema_version": "1",
        "observed_at": "2026-12-13T12:00:00Z",
        "complete": True,
        "records": records if records is not None else [
            {"record_id": "external-a", "schema_version": "1", "payload": {"name": "alpha"}}
        ],
    }
    value.update(overrides)
    return value

def test_arme_validates_allowlisted_declaration_and_never_exposes_credential_ref():
    report = MODULE.audit_instances([declaration()], [], allowed_providers={"fixture"})
    assert report["summary"]["registries"] == 1
    assert report["mutation_enabled"] is False
    assert report["inventory"][0]["credential_ref_present"] is True
    assert "secret://fsa/registry/primary" not in str(report)

def test_arme_rejects_unknown_provider_and_secret_material():
    bad = declaration(provider="untrusted", token="ghp-do-not-leak")
    report = MODULE.audit_instances([bad], [], allowed_providers={"fixture"})
    codes = {item["code"] for item in report["findings"]}
    assert "unknown_provider" in codes
    assert "sensitive_field" in codes
    assert "ghp-do-not-leak" not in str(report)

def test_arme_rejects_non_opaque_credential_values():
    errors = MODULE.validate_declaration(declaration(credential_ref="actual-secret-value"), {"fixture"})
    assert any(item["code"] == "invalid_credential_reference" for item in errors)

def test_arme_reports_duplicate_registry_identity_and_revision_drift():
    report = MODULE.audit_instances(
        [declaration(), declaration(owner="another-owner")],
        [{"registry_id": "registry.primary", "revision": "rev-old"}],
        allowed_providers={"fixture"},
    )
    codes = {item["code"] for item in report["findings"]}
    assert {"duplicate_registry_id", "revision_drift"} <= codes

def test_arme_transition_plan_is_deterministic_and_non_executing():
    args = (declaration(), "degraded")
    kwargs = {"expected_revision": "rev-a", "policy_version": "policy-1", "evidence_refs": ["evidence:1"]}
    first = MODULE.plan_transition(*args, **kwargs)
    second = MODULE.plan_transition(*args, **kwargs)
    assert first == second
    assert first["status"] == "proposed"
    assert first["execution_enabled"] is False
    assert first["mutation_enabled"] is False
    assert first["plan_digest"] == MODULE.digest({key: value for key, value in first.items() if key != "plan_digest"})

def test_arme_blocks_stale_revision_unsupported_transition_and_missing_evidence():
    plan = MODULE.plan_transition(
        declaration(), "retired", expected_revision="stale",
        policy_version="policy-1", evidence_refs=[],
    )
    assert plan["status"] == "blocked"
    assert {"stale_revision", "unsupported_transition", "missing_or_invalid_evidence"} <= set(plan["errors"])

def test_arie_uses_explicit_mapping_and_preserves_source_revision():
    report = MODULE.integrate_snapshots(
        [snapshot()], {"provider.one:external-a": "engine.alpha"},
        canonical_ids={"engine.alpha"}, evaluated_at="2026-12-13T12:30:00Z",
        max_age_seconds=3600, expected_schema_version="1",
    )
    assert report["normalized_records"][0]["canonical_id"] == "engine.alpha"
    assert report["normalized_records"][0]["source_revision"] == "r1"
    assert report["findings"] == []
    assert report["mutation_enabled"] is False

def test_arie_does_not_guess_unmapped_identity():
    report = MODULE.integrate_snapshots(
        [snapshot()], {}, canonical_ids={"engine.alpha"},
        evaluated_at="2026-12-13T12:30:00Z", max_age_seconds=3600,
        expected_schema_version="1",
    )
    assert any(item["code"] == "unmapped_identity" for item in report["findings"])
    assert report["normalized_records"] == []

def test_arie_rejects_unknown_canonical_mapping_target():
    report = MODULE.integrate_snapshots(
        [snapshot()], {"provider.one:external-a": "engine.unknown"},
        canonical_ids={"engine.alpha"}, evaluated_at="2026-12-13T12:30:00Z",
        max_age_seconds=3600, expected_schema_version="1",
    )
    assert any(item["code"] == "unknown_canonical_identity" for item in report["findings"])

def test_arie_detects_duplicate_canonical_identity_across_sources():
    report = MODULE.integrate_snapshots(
        [snapshot("provider.one"), snapshot("provider.two")],
        {"provider.one:external-a": "engine.alpha", "provider.two:external-a": "engine.alpha"},
        canonical_ids={"engine.alpha"}, evaluated_at="2026-12-13T12:30:00Z",
        max_age_seconds=3600, expected_schema_version="1",
    )
    assert any(item["code"] == "duplicate_canonical_identity" for item in report["findings"])
    assert len(report["normalized_records"]) == 1

def test_arie_flags_stale_incomplete_and_schema_mismatched_sources():
    source = snapshot(schema_version="2", complete=False, observed_at="2026-12-10T00:00:00Z")
    source["records"][0]["schema_version"] = "2"
    report = MODULE.integrate_snapshots(
        [source], {"provider.one:external-a": "engine.alpha"},
        canonical_ids={"engine.alpha"}, evaluated_at="2026-12-13T12:30:00Z",
        max_age_seconds=60, expected_schema_version="1",
    )
    codes = {item["code"] for item in report["findings"]}
    assert {"unsupported_schema", "incomplete_source_coverage", "stale_snapshot", "record_schema_mismatch"} <= codes

def test_arie_redacts_sensitive_payload_fields():
    source = snapshot(records=[{
        "record_id": "external-a", "schema_version": "1",
        "payload": {"name": "alpha", "api_token": "never-print-this"},
    }])
    report = MODULE.integrate_snapshots(
        [source], {"provider.one:external-a": "engine.alpha"},
        canonical_ids={"engine.alpha"}, evaluated_at="2026-12-13T12:30:00Z",
        max_age_seconds=3600, expected_schema_version="1",
    )
    assert "never-print-this" not in str(report)
    assert report["normalized_records"][0]["payload"]["api_token"] == "[REDACTED]"

def test_arie_invalid_timezone_and_invalid_freshness_policy_are_reported():
    report = MODULE.integrate_snapshots(
        [snapshot(observed_at="2026-12-13T12:00:00")],
        {"provider.one:external-a": "engine.alpha"}, canonical_ids={"engine.alpha"},
        evaluated_at="not-a-time", max_age_seconds=-1, expected_schema_version="1",
    )
    codes = {item["code"] for item in report["findings"]}
    assert {"invalid_evaluation_time", "invalid_freshness_policy", "invalid_observation_time"} <= codes

def test_arie_finding_ids_and_report_order_are_stable():
    kwargs = {
        "snapshots": [snapshot()], "mappings": {},
        "canonical_ids": set(), "evaluated_at": "2026-12-13T12:30:00Z",
        "max_age_seconds": 3600, "expected_schema_version": "1",
    }
    assert MODULE.integrate_snapshots(**kwargs) == MODULE.integrate_snapshots(**kwargs)

def test_finding_id_is_content_addressed():
    assert MODULE.stable_finding_id("x", "y", {"b": 2, "a": 1}) == MODULE.stable_finding_id("x", "y", {"a": 1, "b": 2})


def test_arme_malformed_provider_and_lifecycle_types_fail_without_crashing():
    errors = MODULE.validate_declaration(
        declaration(provider={"unhashable": True}, lifecycle=["available"]),
        {"fixture"},
    )
    assert any(item["code"] == "unknown_provider" for item in errors)
    assert any(item["code"] == "invalid_lifecycle" for item in errors)

def test_arme_malformed_transition_types_fail_closed():
    plan = MODULE.plan_transition(
        declaration(lifecycle=[]), [], expected_revision="rev-a",
        policy_version="policy-1", evidence_refs=[{"not": "a string"}],
    )
    assert plan["status"] == "blocked"
    assert "unknown_lifecycle_state" in plan["errors"]
    assert plan["evidence_refs"] == []

def test_arie_malformed_mapping_table_and_snapshot_revision_fail_without_crashing():
    source = snapshot(revision=["bad", "revision"])
    report = MODULE.integrate_snapshots(
        [source], None, canonical_ids={"engine.alpha"},
        evaluated_at="2026-12-13T12:30:00Z", max_age_seconds=3600,
        expected_schema_version="1",
    )
    codes = {item["code"] for item in report["findings"]}
    assert {"invalid_mapping_table", "invalid_snapshot_identity"} <= codes
    assert report["source_revisions"] == []


def test_arie_invalid_mapping_target_type_fails_without_crashing():
    report = MODULE.integrate_snapshots(
        [snapshot()], {"provider.one:external-a": ["not", "an", "id"]},
        canonical_ids={"engine.alpha"}, evaluated_at="2026-12-13T12:30:00Z",
        max_age_seconds=3600, expected_schema_version="1",
    )
    assert any(item["code"] == "invalid_mapping_target" for item in report["findings"])

def test_arme_and_arie_null_collections_fail_closed():
    audit = MODULE.audit_instances(None, None, allowed_providers={"fixture"})
    integrated = MODULE.integrate_snapshots(
        None, {}, canonical_ids=set(), evaluated_at="2026-12-13T12:30:00Z",
        max_age_seconds=3600, expected_schema_version="1",
    )
    assert any(item["code"] == "invalid_declaration" for item in audit["findings"])
    assert integrated["summary"]["snapshots"] == 1
    assert any(item["code"] == "invalid_snapshot" for item in integrated["findings"])


def test_arme_rejects_raw_credential_metadata_but_allows_opaque_reference():
    errors = MODULE.validate_declaration(
        declaration(credential="plain-text-secret"),
        {"fixture"},
    )
    assert any(item["code"] == "sensitive_field" for item in errors)
    clean = MODULE.validate_declaration(declaration(), {"fixture"})
    assert not any(item["code"] == "sensitive_field" for item in clean)
