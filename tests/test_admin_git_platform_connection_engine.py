"""Offline safety and determinism tests for the admin Git-platform engine."""
import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("admin_git_platform_connection_engine",
    ROOT / "scripts" / "admin_git_platform_connection_engine.py")
ENGINE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(ENGINE)


def snapshot(**overrides):
    value = {
        "provider": "github", "api_instance": "https://api.github.com",
        "repository_id": "12345", "repository": "owner/repo",
        "principal": "app:installation:77", "observed_at": "2026-12-31T20:00:00Z",
        "api_version": "2022-11-28", "revision": "etag:abc",
        "pagination_complete": True, "permissions": {"administration": "read"},
        "settings": {"branch_protection": {"enforce_admins": False,
            "required_status_checks": {"strict": True, "contexts": ["CI Required"]}},
            "rulesets": {"enforcement": "active", "bypass_actors": []}},
    }
    value.update(overrides)
    return value


def test_snapshot_digest_is_deterministic():
    a = ENGINE.normalize_snapshot(snapshot())
    b = ENGINE.normalize_snapshot(snapshot())
    assert a["snapshot_digest"] == b["snapshot_digest"]


def test_snapshot_rejects_incomplete_pagination():
    raw = snapshot(pagination_complete=False)
    try:
        ENGINE.normalize_snapshot(raw)
    except ENGINE.EngineError as exc:
        assert "pagination" in str(exc)
    else:
        raise AssertionError("incomplete snapshot accepted")


def test_snapshot_rejects_unknown_provider():
    try:
        ENGINE.normalize_snapshot(snapshot(provider="bitbucket"))
    except ENGINE.EngineError as exc:
        assert "unsupported provider" in str(exc)
    else:
        raise AssertionError("unknown provider accepted")


def test_snapshot_requires_timezone_aware_timestamp():
    try:
        ENGINE.normalize_snapshot(snapshot(observed_at="2026-12-31T20:00:00"))
    except ENGINE.EngineError as exc:
        assert "timezone" in str(exc)
    else:
        raise AssertionError("naive timestamp accepted")


def test_plan_is_deterministic_and_only_contains_allowlisted_paths():
    desired = {"branch_protection": {"enforce_admins": True}}
    first = ENGINE.build_plan(snapshot(), desired)
    second = ENGINE.build_plan(snapshot(), desired)
    assert first == second
    assert first["status"] == "planned"
    assert first["operations"][0]["path"] == "branch_protection.enforce_admins"
    assert first["apply_enabled"] is False


def test_plan_blocks_unallowlisted_settings():
    plan = ENGINE.build_plan(snapshot(), {"repository": {"allow_auto_merge": False}})
    assert plan["status"] == "blocked"
    assert plan["blocked_paths"] == ["repository.allow_auto_merge"]
    assert plan["operations"] == []


def test_plan_no_change_is_explicit():
    plan = ENGINE.build_plan(snapshot(), {"branch_protection": {"enforce_admins": False}})
    assert plan["status"] == "no_change"
    assert plan["operations"] == []


def test_plan_binds_repository_principal_and_state_digests():
    plan = ENGINE.build_plan(snapshot(), {"branch_protection": {"enforce_admins": True}})
    assert plan["provider_identity"]["repository_id"] == "12345"
    assert plan["principal"] == "app:installation:77"
    assert len(plan["current_snapshot_digest"]) == 64
    assert len(plan["target_state_digest"]) == 64
    assert len(plan["plan_digest"]) == 64


def test_authorization_must_bind_exact_plan_and_expiry():
    plan = ENGINE.build_plan(snapshot(), {"branch_protection": {"enforce_admins": True}})
    authorization = {
        "provider_identity": plan["provider_identity"], "principal": plan["principal"],
        "operation_ids": [item["operation_id"] for item in plan["operations"]],
        "current_snapshot_digest": plan["current_snapshot_digest"],
        "target_state_digest": plan["target_state_digest"], "plan_digest": plan["plan_digest"],
        "expires_at": "2099-01-01T00:00:00Z", "decision": "allow",
    }
    assert "provider permission evidence does not prove administration:write" in ENGINE.validate_authorization(plan, authorization)
    writable_snapshot = snapshot(permissions={"administration": "write"})
    writable_plan = ENGINE.build_plan(writable_snapshot, {"branch_protection": {"enforce_admins": True}})
    authorization.update({
        "provider_identity": writable_plan["provider_identity"],
        "principal": writable_plan["principal"],
        "operation_ids": [item["operation_id"] for item in writable_plan["operations"]],
        "current_snapshot_digest": writable_plan["current_snapshot_digest"],
        "target_state_digest": writable_plan["target_state_digest"],
        "plan_digest": writable_plan["plan_digest"],
    })
    assert ENGINE.validate_authorization(writable_plan, authorization) == []
    authorization["target_state_digest"] = "stale"
    assert any("target_state_digest mismatch" in error
               for error in ENGINE.validate_authorization(plan, authorization))



def test_plan_preserves_nested_allowlisted_status_check_object():
    desired = {"branch_protection": {"required_status_checks": {
        "strict": True, "contexts": ["CI Required", "PR Gate"]}}}
    plan = ENGINE.build_plan(snapshot(), desired)
    assert plan["status"] == "planned"
    assert plan["operations"][0]["path"] == "branch_protection.required_status_checks"
    assert plan["operations"][0]["after"] == desired["branch_protection"]["required_status_checks"]


def test_contract_json_schema_validates_snapshot_plan_and_authorization():
    import json
    import jsonschema

    schema = json.loads((ROOT / "schemas" / "admin-git-platform-connection.schema.json").read_text(encoding="utf-8"))
    jsonschema.Draft202012Validator.check_schema(schema)
    snapshot_validator = jsonschema.Draft202012Validator({"$ref": "#/$defs/snapshot", "$defs": schema["$defs"]})
    plan_validator = jsonschema.Draft202012Validator({"$ref": "#/$defs/plan", "$defs": schema["$defs"]})
    auth_validator = jsonschema.Draft202012Validator({"$ref": "#/$defs/authorization", "$defs": schema["$defs"]})
    normalized = ENGINE.normalize_snapshot(snapshot())
    plan = ENGINE.build_plan(snapshot(), {"branch_protection": {"enforce_admins": True}})
    assert list(snapshot_validator.iter_errors(snapshot())) == []
    assert list(plan_validator.iter_errors(plan)) == []
    auth = {
        "provider_identity": plan["provider_identity"], "principal": plan["principal"],
        "operation_ids": [item["operation_id"] for item in plan["operations"]],
        "current_snapshot_digest": plan["current_snapshot_digest"],
        "target_state_digest": plan["target_state_digest"], "plan_digest": plan["plan_digest"],
        "expires_at": "2099-01-01T00:00:00Z", "decision": "allow",
    }
    assert list(auth_validator.iter_errors(auth)) == []
    assert len(normalized["snapshot_digest"]) == 64


def test_apply_is_fail_closed_without_provider_side_effects():
    result = ENGINE.run("apply", {})
    assert result["status"] == "blocked"
    assert result["side_effects"] == "none"
    assert "no qualified provider adapter" in result["reason"]


def test_discovery_does_not_claim_live_adapter_support():
    result = ENGINE.run("discover", {})
    assert result["providers"]["github"]["adapter"] == "not_implemented"
    assert result["providers"]["github"]["write"] == "disabled"


def test_audit_is_read_only_and_emits_normalized_snapshot():
    result = ENGINE.run("audit", {"snapshot": snapshot()})
    assert result["status"] == "observed"
    assert result["side_effects"] == "read_only"
    assert len(result["snapshot"]["snapshot_digest"]) == 64
