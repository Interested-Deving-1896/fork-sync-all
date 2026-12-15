from __future__ import annotations
import importlib.util
from pathlib import Path
import sys
ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("agnostic_quarantine_engine", ROOT / "scripts" / "agnostic_quarantine_engine.py")
MODULE = importlib.util.module_from_spec(SPEC)
assert SPEC and SPEC.loader
sys.modules[SPEC.name] = MODULE
SPEC.loader.exec_module(MODULE)
NOW = "2026-12-14T12:00:00Z"
DIGEST = "a" * 64


def subject(**overrides):
    value = {
        "schema_version": 1, "quarantine_id": "q-001",
        "subject": {"kind": "repository", "provider": "github", "host": "github.com", "namespace": "owner", "resource_id": "repo", "revision": "sha-123"},
        "provider": {"id": "github:github.com", "capability_snapshot_id": "cap-1", "isolation_capabilities": ["disable_actions", "restrict_access"]},
        "reason": "verified policy trigger", "classification": "high",
        "policy": {"policy_id": "policy-1", "version": "1.0", "required_controls": ["disable_actions"]},
        "evidence": [{"evidence_id": "ev-1", "digest": DIGEST, "observed_at": NOW, "source_revision": "sha-123", "verified": True}],
        "observed_at": NOW, "review": {"owner": "security-team", "deadline": "2026-12-15T12:00:00Z"}
    }
    value.update(overrides)
    return value


def test_assessment_is_deterministic_and_proposes_no_execution():
    first, second = MODULE.assess(subject(), now=NOW), MODULE.assess(subject(), now=NOW)
    assert first == second and first["status"] == "authorization_required"
    assert first["authorization"] == {"authority": "#1011", "decision": "not_requested"}
    assert first["execution"] == "none" and first["read_only"] is True


def test_missing_or_unverified_evidence_fails_closed():
    value = subject(); value["evidence"][0]["verified"] = False
    report = MODULE.assess(value, now=NOW)
    assert report["status"] == "blocked" and any("not independently verified" in x for x in report["blockers"])


def test_stale_or_revision_mismatched_evidence_fails_closed():
    value = subject(); value["evidence"][0]["source_revision"] = "old-sha"; value["evidence"][0]["observed_at"] = "2026-12-01T00:00:00Z"
    report = MODULE.assess(value, now=NOW)
    assert report["status"] == "blocked"
    assert any("exact subject revision" in x for x in report["blockers"]) and any("stale" in x for x in report["blockers"])


def test_unknown_provider_capability_blocks_plan():
    value = subject(); value["policy"]["required_controls"] = ["disable_actions", "freeze_deployments"]
    report = MODULE.assess(value, now=NOW)
    assert report["status"] == "blocked" and any("freeze_deployments" in x for x in report["blockers"])


def test_unknown_classification_fails_closed():
    report = MODULE.assess(subject(classification="maybe"), now=NOW)
    assert report["status"] == "blocked"
    assert any("classification is unknown or unsupported" in x for x in report["blockers"])


def test_empty_control_set_is_rejected():
    value = subject(); value["policy"]["required_controls"] = []
    try: MODULE.assess(value, now=NOW)
    except MODULE.ContractError: pass
    else: raise AssertionError("empty isolation control set must fail")


def test_missing_exact_subject_revision_is_rejected():
    value = subject(); value["subject"].pop("revision")
    try: MODULE.assess(value, now=NOW)
    except MODULE.ContractError: pass
    else: raise AssertionError("missing exact subject revision must fail")


def test_authorization_is_external_exactly_bound_and_never_executes():
    plan = MODULE.assess(subject(), now=NOW)
    assert MODULE.assess_quarantining(plan, None, now=NOW)["status"] == "blocked"
    auth = {"authority": "#1011", "decision": "allow", "plan_id": plan["plan_id"], "subject_identity": plan["subject_identity"],
            "operation": "quarantine", "controls": plan["controls"], "credential_class": "github-app-installation",
            "operation_id": "op-1", "expires_at": "2026-12-14T13:00:00Z", "one_time": True, "preconditions_verified": True}
    result = MODULE.assess_quarantining(plan, auth, now=NOW)
    assert result["status"] == "external_executor_handoff_required"
    assert result["execution"] == "not_implemented_no_provider_writer" and result["provider_mutation_performed"] is False


def test_expired_or_wrong_target_authorization_is_denied():
    plan = MODULE.assess(subject(), now=NOW)
    auth = {"authority": "#1011", "decision": "allow", "plan_id": plan["plan_id"], "subject_identity": {"resource_id": "different"},
            "operation": "quarantine", "controls": plan["controls"], "credential_class": "github-app-installation",
            "operation_id": "op-1", "expires_at": "2026-12-14T11:00:00Z", "one_time": True, "preconditions_verified": True}
    result = MODULE.assess_quarantining(plan, auth, now=NOW)
    assert result["status"] == "blocked" and any("expired" in x or "subject_identity" in x for x in result["blockers"])


def test_partial_quarantine_never_becomes_release_eligible():
    state = {"schema_version": 1, "quarantine_id": "q-001", "subject_revision": "sha-123", "state": "partially_quarantined",
             "verified_controls": ["disable_actions"], "unverified_controls": ["restrict_access"],
             "required_controls": ["disable_actions", "restrict_access"], "observed_at": NOW, "max_observation_age_seconds": 3600,
             "review": {"owner": "security-team", "due_at": "2026-12-15T12:00:00Z"},
             "release_conditions": ["owner approval"], "release_conditions_verified": True}
    report = MODULE.monitor_quarantined(state, now=NOW)
    assert report["status"] == "review_required" and report["release"]["eligible"] is False
    assert report["release"]["proposal_only"] is True and report["release_performed"] is False


def test_empty_required_state_controls_are_rejected():
    state = {"schema_version": 1, "quarantine_id": "q-001", "subject_revision": "sha-123", "state": "quarantined_verified",
             "verified_controls": [], "unverified_controls": [], "required_controls": [], "observed_at": NOW,
             "review": {"owner": None, "due_at": None}, "release_conditions": ["approval"], "release_conditions_verified": True}
    try: MODULE.monitor_quarantined(state, now=NOW)
    except MODULE.ContractError: pass
    else: raise AssertionError("empty required control set must fail")


def test_expiry_never_automatically_releases_quarantine():
    state = {"schema_version": 1, "quarantine_id": "q-001", "subject_revision": "sha-123", "state": "quarantined_verified",
             "verified_controls": ["disable_actions"], "unverified_controls": [], "required_controls": ["disable_actions"],
             "observed_at": NOW, "max_observation_age_seconds": 3600, "review": {"owner": None, "due_at": "2026-12-13T12:00:00Z"},
             "release_conditions": ["expiry"], "release_conditions_verified": True}
    report = MODULE.monitor_quarantined(state, now=NOW)
    assert report["review"]["overdue"] is True and report["release"]["eligible"] is False and report["release_performed"] is False


def test_verified_state_emits_only_a_release_proposal():
    state = {"schema_version": 1, "quarantine_id": "q-001", "subject_revision": "sha-123", "state": "quarantined_verified",
             "verified_controls": ["disable_actions"], "unverified_controls": [], "required_controls": ["disable_actions"],
             "observed_at": NOW, "max_observation_age_seconds": 3600, "review": {"owner": "security-team", "due_at": "2026-12-15T12:00:00Z"},
             "release_conditions": ["independent approval"], "release_conditions_verified": True}
    report = MODULE.monitor_quarantined(state, now=NOW)
    assert report["release"]["eligible"] is True and report["release"]["proposal_only"] is True
    assert report["execution"] == "none" and report["release_performed"] is False


def test_boolean_schema_version_is_rejected():
    try: MODULE.assess(subject(schema_version=True), now=NOW)
    except MODULE.ContractError: pass
    else: raise AssertionError("boolean is not an integer schema version")

def test_non_string_evidence_digest_fails_closed():
    value = subject()
    value["evidence"][0]["digest"] = 12345
    report = MODULE.assess(value, now=NOW)
    assert report["status"] == "blocked"
    assert any("valid SHA-256 string" in item for item in report["blockers"])


def test_boolean_plan_schema_version_is_rejected():
    plan = MODULE.assess(subject(), now=NOW)
    plan["schema_version"] = True
    try: MODULE.assess_quarantining(plan, None, now=NOW)
    except MODULE.ContractError: pass
    else: raise AssertionError("boolean plan schema version must fail")


def test_malformed_plan_identity_and_blockers_are_rejected():
    plan = MODULE.assess(subject(), now=NOW)
    plan["subject_identity"].pop("revision")
    try: MODULE.assess_quarantining(plan, None, now=NOW)
    except MODULE.ContractError: pass
    else: raise AssertionError("incomplete subject identity must fail")
    plan = MODULE.assess(subject(), now=NOW)
    plan["blockers"] = "not-an-array"
    try: MODULE.assess_quarantining(plan, None, now=NOW)
    except MODULE.ContractError: pass
    else: raise AssertionError("malformed blockers must fail")


def test_non_string_classification_fails_closed():
    report = MODULE.assess(subject(classification=["high"]), now=NOW)
    assert report["status"] == "blocked"
    assert any("classification is unknown or unsupported" in item for item in report["blockers"])

def test_tampered_plan_content_fails_canonical_integrity_check():
    plan = MODULE.assess(subject(), now=NOW)
    plan["policy"]["version"] = "9.9"
    try: MODULE.assess_quarantining(plan, None, now=NOW)
    except MODULE.ContractError as exc:
        assert "canonical plan_id" in str(exc)
    else: raise AssertionError("tampered plan content must fail before authorization handoff")
