import importlib.util
from pathlib import Path

MODULE = Path(__file__).resolve().parents[1] / "scripts" / "dispatch_connection_qualification.py"
spec = importlib.util.spec_from_file_location("dispatch_connection_qualification", MODULE)
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)


def evidence():
    return {
        "schema_version": 1,
        "provider": "github",
        "target": {
            "instance": "github.com", "repository": "owner/repo",
            "workflow": "ci.yml", "ref": "main", "resolved_sha": "a" * 40,
        },
        "observed_at": "2027-01-01T12:00:00Z",
        "evaluation_time": "2027-01-01T12:01:00Z",
        "policy": {"max_age_seconds": 900},
        "connection": {"configured": True, "adapter_available": True},
        "authentication": {
            "authenticated": True, "principal": "app:123",
            "credential_provenance": "installation:456",
        },
        "endpoint": {"reachable": True},
        "permissions": {"discover": True, "dispatch": True, "run_lookup": True},
        "caller_surface": {"dispatch_operation_exposed": True},
        "workflow_capability": {
            "dispatch_supported": True, "input_schema_verified": True,
            "event": "workflow_dispatch", "protected_environment": False,
            "provider_controls_verified": False,
        },
    }


def test_complete_revision_pinned_evidence_qualifies_but_never_authorizes_or_dispatches():
    result = mod.qualify(evidence())
    assert result["qualification"] == "qualified"
    assert result["provider_dispatch_capable"] is True
    assert result["target"]["resolved_sha"] == "a" * 40
    assert result["execution_authorized"] is False
    assert result["dispatch_executed"] is False


def test_connected_provider_without_caller_dispatch_surface_is_not_capable():
    item = evidence()
    item["caller_surface"]["dispatch_operation_exposed"] = False
    result = mod.qualify(item)
    assert result["qualification"] == "not_qualified"
    assert "caller_dispatch_operation_exposed" in result["failed_checks"]


def test_permission_without_workflow_dispatch_support_is_not_capable():
    item = evidence()
    item["workflow_capability"]["dispatch_supported"] = False
    result = mod.qualify(item)
    assert "workflow_dispatch_supported" in result["failed_checks"]


def test_stale_or_future_evidence_is_inconclusive():
    item = evidence()
    item["evaluation_time"] = "2027-01-01T13:00:00Z"
    assert mod.qualify(item)["qualification"] == "inconclusive"
    item["evaluation_time"] = "2027-01-01T11:59:00Z"
    assert mod.qualify(item)["qualification"] == "inconclusive"


def test_protected_environment_requires_provider_controls_evidence():
    item = evidence()
    item["workflow_capability"]["protected_environment"] = True
    result = mod.qualify(item)
    assert "protected_policy_controls_verified" in result["failed_checks"]
    item["workflow_capability"]["provider_controls_verified"] = True
    assert mod.qualify(item)["qualification"] == "qualified"


def test_missing_scope_fails_closed():
    item = evidence()
    item["permissions"]["dispatch"] = False
    assert "dispatch_permission" in mod.qualify(item)["failed_checks"]


def test_secret_material_is_rejected_without_echoing_value():
    item = evidence()
    item["authentication"]["access_token"] = "do-not-print-this"
    try:
        mod.qualify(item)
    except mod.QualificationError as exc:
        assert "do-not-print-this" not in str(exc)
    else:
        raise AssertionError("credential material must be rejected")


def test_credential_provenance_must_be_a_non_secret_opaque_identifier():
    item = evidence()
    item["authentication"]["credential_provenance"] = "Bearer eyJhbGciOiJub25lIn0"
    assert "authentication_established" in mod.qualify(item)["failed_checks"]


def test_exact_resolved_git_object_id_is_mandatory():
    item = evidence()
    del item["target"]["resolved_sha"]
    try:
        mod.qualify(item)
    except mod.QualificationError:
        pass
    else:
        raise AssertionError("missing resolved SHA must be rejected")
    item = evidence()
    item["target"]["resolved_sha"] = "not-a-git-object-id"
    try:
        mod.qualify(item)
    except mod.QualificationError:
        pass
    else:
        raise AssertionError("malformed resolved SHA must be rejected")


def test_timezone_is_mandatory():
    item = evidence()
    item["observed_at"] = "2027-01-01T12:00:00"
    try:
        mod.qualify(item)
    except mod.QualificationError:
        pass
    else:
        raise AssertionError("timezone-less timestamp must fail")


def test_unknown_provider_and_malformed_target_are_rejected():
    item = evidence()
    item["provider"] = "unknown"
    try:
        mod.qualify(item)
    except mod.QualificationError:
        pass
    else:
        raise AssertionError("unknown provider must fail")
    item = evidence()
    item["target"]["workflow"] = ""
    try:
        mod.qualify(item)
    except mod.QualificationError:
        pass
    else:
        raise AssertionError("empty workflow identity must fail")
