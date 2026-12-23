import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SCHEMA = json.loads((ROOT / "schemas" / "reviewer-policy.schema.json").read_text())
POLICY = json.loads((ROOT / "config" / "reviewer-policy.example.json").read_text())


def test_default_maintainer_is_configured_for_personal_and_osp_ooc_scope():
    assert POLICY["scope"]["personal_owner"] == "Interested-Deving-1896"
    assert set(POLICY["scope"]["organizations"]) == {
        "OpenOS-Project-OSP",
        "OpenOS-Project-Ecosystem-OOC",
    }
    assert POLICY["defaults"]["primary_human_maintainer"] == "Interested-Deving-1896"
    assert POLICY["defaults"]["default_touching_member"] == "Interested-Deving-1896"
    assert POLICY["defaults"]["default_reviewer_for_others_work"] == "Interested-Deving-1896"


def test_founder_lead_maintainer_author_exemption_is_explicit_and_narrow():
    exemption = POLICY["author_exemption"]
    assert exemption["enabled"] is True
    assert exemption["logins"] == ["Interested-Deving-1896"]
    assert set(exemption["role_basis"]) == {"creator", "founder", "lead_maintainer", "lead_developer"}
    assert exemption["scope"] == "author_identity_only"
    assert "authorization_gate_1011" in exemption["does_not_bypass"]
    assert "merge_authorization" in exemption["does_not_bypass"]


def test_author_and_conflicted_reviewer_are_never_independent():
    assert POLICY["routing"]["exclude_author"] is True
    assert POLICY["routing"]["exclude_conflicted"] is True
    assert POLICY["routing"]["require_permission_verification"] is True


def test_sole_contributor_attestation_is_not_independent_approval():
    attestation = POLICY["self_attestation"]
    assert attestation["enabled"] is True
    assert attestation["record_type"] == "sole_contributor_attestation"
    assert attestation["counts_as_independent_approval"] is False
    assert attestation["may_satisfy_low_risk_local_checkpoint"] is True
    assert {
        "security_sensitive", "authorization_control", "workflow_privilege",
        "credential", "infrastructure_control", "data_loss", "production",
        "release_or_deployment", "mirror_propagation",
    } <= set(attestation["blocked_risk_classes"])


def test_vouch_and_automation_are_evidence_not_human_approval():
    evidence = POLICY["evidence"]
    assert evidence["vouch_is_trust_only"] is True
    assert evidence["automated_checks_are_not_human_approval"] is True
    assert evidence["bind_to_head_sha"] is True
    assert evidence["invalidate_on_head_change"] is True


def test_policy_is_report_only_and_pending_authoritative_registration():
    enforcement = POLICY["enforcement"]
    assert enforcement["mode"] == "report_only"
    assert enforcement["merge_authorized"] is False
    assert enforcement["provider_writes_authorized"] is False
    assert enforcement["engine_registration"] == "pending_1168_1175"


def test_schema_is_closed_and_requires_core_policy_sections():
    assert SCHEMA["$schema"] == "https://json-schema.org/draft/2020-12/schema"
    assert SCHEMA["additionalProperties"] is False
    assert set(SCHEMA["required"]) == {
        "schema_version", "policy_id", "scope", "defaults", "author_exemption",
        "routing", "self_attestation", "evidence", "enforcement",
    }
