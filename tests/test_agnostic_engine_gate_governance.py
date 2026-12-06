"""Tests for the read-only Agnostic Engine Gate Governance capability."""
import importlib.util
from pathlib import Path

MODULE_PATH = Path(__file__).resolve().parents[1] / "scripts" / "agnostic_engine_gate_governance.py"
SPEC = importlib.util.spec_from_file_location("agnostic_engine_gate_governance", MODULE_PATH)
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)

def profile(**overrides):
    value = {
        "profile_schema_version": 1, "profile_id": "sample-engine", "engine_id": "sample-engine",
        "owner": {"issue_ref": "#1168"}, "risk_class": "high", "safety_class": "plan_only",
        "capabilities": ["engine-gate.audit"], "mutation_classes": ["none"],
        "required_approvals": ["human-review"],
        "required_evidence": [
            {"id": "registry-identity", "owner_issue": "#1168", "verification_method": "exact-revision registry read", "required": True},
            {"id": "writer-boundary", "owner_issue": "#1352", "verification_method": "independent bypass test", "required": True}],
        "provider_capabilities": ["github.read"], "credential_classes": ["read-only-app"],
        "workflow_bindings": [{"provider": "github", "workflow": "audit.yml", "purpose": "read-only audit"}],
        "execution_boundary": "plan_only", "verification_boundary": "independent_audit",
        "dependencies": ["global-authorization-gate"],
        "recovery_behavior": "No mutation is attempted; blocked evidence is reported for review."
    }
    value.update(overrides)
    return value

def evidence_for(value, **overrides):
    doc = {
        "schema_version": 1, "engine_id": value["engine_id"], "profile_id": value["profile_id"],
        "profile_sha256": MODULE.profile_fingerprint(value), "source_revision": "a" * 40,
        "observed_at": "2026-12-06T00:00:00Z",
        "evidence": [
            {"requirement_id": "registry-identity", "status": "verified", "source_revision": "a" * 40, "observed_at": "2026-12-06T00:00:00Z"},
            {"requirement_id": "writer-boundary", "status": "verified", "source_revision": "a" * 40, "observed_at": "2026-12-06T00:00:00Z"}]}
    doc.update(overrides)
    return doc

def test_complete_exact_revision_evidence_satisfies_profile_without_authorizing():
    value = profile()
    report = MODULE.evaluate_evidence(value, evidence_for(value))
    assert report["gate_profile_status"] == "satisfied"
    assert report["authorization_decision"] == "not_evaluated"
    assert report["execution"] == "none"
    assert report["read_only"] is True

def test_missing_required_evidence_fails_closed():
    value = profile()
    report = MODULE.evaluate_evidence(value, evidence_for(value, evidence=[]))
    assert report["gate_profile_status"] == "blocked"
    assert any(item["code"] == "missing_required_evidence" for item in report["blockers"])

def test_stale_evidence_fails_closed():
    value = profile()
    doc = evidence_for(value)
    doc["evidence"][0]["source_revision"] = "b" * 40
    report = MODULE.evaluate_evidence(value, doc)
    assert report["gate_profile_status"] == "blocked"
    assert any(item["code"] == "stale_required_evidence" for item in report["blockers"])

def test_duplicate_evidence_is_contradictory():
    value = profile()
    doc = evidence_for(value)
    doc["evidence"].append(dict(doc["evidence"][0]))
    report = MODULE.evaluate_evidence(value, doc)
    assert report["gate_profile_status"] == "blocked"
    assert any(item["code"] == "contradictory_evidence" for item in report["blockers"])

def test_unknown_requirement_is_unsupported():
    value = profile()
    doc = evidence_for(value)
    doc["evidence"].append({"requirement_id": "not-registered", "status": "verified", "source_revision": "a" * 40, "observed_at": "2026-12-06T00:00:00Z"})
    report = MODULE.evaluate_evidence(value, doc)
    assert report["gate_profile_status"] == "blocked"
    assert any(item["code"] == "unsupported_requirement" for item in report["blockers"])

def test_profile_fingerprint_mismatch_blocks_evidence():
    value = profile()
    report = MODULE.evaluate_evidence(value, evidence_for(value, profile_sha256="0" * 64))
    assert report["gate_profile_status"] == "blocked"
    assert any(item["code"] == "profile_fingerprint_mismatch" for item in report["blockers"])

def test_read_only_profile_cannot_declare_live_mutations():
    errors = MODULE.validate_profile(profile(mutation_classes=["repository_content"]))
    assert any("cannot declare live mutation classes" in error for error in errors)

def test_incompatible_execution_and_safety_classes_are_rejected():
    errors = MODULE.validate_profile(profile(safety_class="controlled_write", execution_boundary="plan_only"))
    assert any("conflicts" in error for error in errors)

def test_invalid_or_incomplete_profile_fails_closed():
    value = profile()
    del value["required_approvals"]
    assert any("required_approvals" in error for error in MODULE.validate_profile(value))

def test_output_is_deterministic():
    value, doc = profile(), None
    doc = evidence_for(value)
    assert MODULE.evaluate_evidence(value, doc) == MODULE.evaluate_evidence(value, doc)

def test_malformed_enum_types_are_rejected_without_crashing():
    value = profile(risk_class=["critical"], safety_class=["plan_only"], execution_boundary=["plan_only"])
    errors = MODULE.validate_profile(value)
    assert any("risk_class" in error for error in errors)
    assert any("safety_class" in error for error in errors)
    assert any("execution_boundary" in error for error in errors)

def test_mutable_or_unpinned_evidence_revision_fails_closed():
    value = profile()
    doc = evidence_for(value, source_revision="main")
    report = MODULE.evaluate_evidence(value, doc)
    assert report["gate_profile_status"] == "blocked"
    assert any(item["code"] == "invalid_source_revision" for item in report["blockers"])


def test_naive_or_malformed_observation_timestamps_fail_closed():
    value = profile()
    doc = evidence_for(value, observed_at="2026-12-06T00:00:00")
    report = MODULE.evaluate_evidence(value, doc)
    assert report["gate_profile_status"] == "blocked"
    assert any(item["code"] == "invalid_observed_at" for item in report["blockers"])



def test_four_lifecycle_domains_have_separate_fail_closed_gate_profiles():
    profile_dir = Path(__file__).resolve().parents[1] / "profiles"
    expected = {
        "agnostic-contracts", "agnostic-contracting",
        "agnostic-contracted", "agnostic-contractor",
    }
    observed = set()
    for profile_id in sorted(expected):
        value = __import__("json").loads((profile_dir / f"{profile_id}.json").read_text(encoding="utf-8"))
        observed.add(value["profile_id"])
        assert value["engine_id"] == "agnostic-contract-lifecycle"
        assert MODULE.validate_profile(value) == []
        assert value["safety_class"] == "plan_only"
        assert value["execution_boundary"] == "plan_only"
        assert value["mutation_classes"] == ["none", "plan"]
        assert value["provider_capabilities"] == []
        assert value["credential_classes"] == []
        required = {item["id"] for item in value["required_evidence"] if item["required"]}
        assert {"uaapi-canonical-contract", "fsa-consumer-conformance",
                "global-policy-evaluation", "operation-identity",
                "writer-boundary-coverage"} <= required
    assert observed == expected


def test_lifecycle_profile_remains_blocked_without_gate_and_writer_evidence():
    import json
    profile_path = Path(__file__).resolve().parents[1] / "profiles" / "agnostic-contracts.json"
    value = json.loads(profile_path.read_text(encoding="utf-8"))
    revision = "a" * 40
    doc = {
        "schema_version": 1, "engine_id": value["engine_id"],
        "profile_id": value["profile_id"], "profile_sha256": MODULE.profile_fingerprint(value),
        "source_revision": revision, "observed_at": "2026-12-06T00:00:00Z",
        "evidence": [
            {"requirement_id": "uaapi-canonical-contract", "status": "verified",
             "source_revision": revision, "observed_at": "2026-12-06T00:00:00Z"},
            {"requirement_id": "fsa-consumer-conformance", "status": "verified",
             "source_revision": revision, "observed_at": "2026-12-06T00:00:00Z"}
        ]
    }
    report = MODULE.evaluate_evidence(value, doc)
    missing = {item["detail"] for item in report["blockers"] if item["code"] == "missing_required_evidence"}
    assert report["gate_profile_status"] == "blocked"
    assert any("global-policy-evaluation" in detail for detail in missing)
    assert any("operation-identity" in detail for detail in missing)
    assert any("writer-boundary-coverage" in detail for detail in missing)
    assert report["authorization_decision"] == "not_evaluated"
    assert report["execution"] == "none"


def test_gate_evidence_schema_requires_exact_revision_and_digest():
    import json
    schema_path = Path(__file__).resolve().parents[1] / "schema" / "engine-gate-evidence.schema.json"
    schema = json.loads(schema_path.read_text(encoding="utf-8"))
    assert schema["properties"]["source_revision"]["pattern"] == "^(?:[0-9a-f]{40}|[0-9a-f]{64})$"
    assert schema["properties"]["profile_sha256"]["pattern"] == "^[a-f0-9]{64}$"

