"""Tests for the offline-only installation planner."""
import importlib.util
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("installation_plan", ROOT / "scripts" / "installation-plan.py")
assert SPEC and SPEC.loader
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)
SHA = "a" * 40
DIGEST = "b" * 64

def request():
    return {
        "schema_version": 1, "operation_id": "install-plan-001",
        "source": {"repository": "https://github.com/example/tool", "revision": SHA, "artifact_sha256": DIGEST, "license_id": "MIT"},
        "target": {"project": "BDFS", "os": "Linux", "distribution": "Debian", "version": "13", "architecture": "amd64", "installation_class": "git_release_artifact"},
        "adapter": {"id": "github-release-artifact", "revision": SHA, "supported_installation_classes": ["git_release_artifact"]},
        "authorization": {"required": True, "reference": None},
    }

def test_valid_request_builds_blocked_non_executable_plan():
    plan = MODULE.build_plan(request())
    assert plan["execution_enabled"] is False and plan["side_effects"] == "none"
    assert plan["status"] == "blocked" and "executor_not_implemented" in plan["blocked_reasons"]
    assert "operation_bound_authorization_reference_missing" in plan["blocked_reasons"]

def test_plan_is_deterministic_and_binds_request_digest():
    value = request()
    assert MODULE.build_plan(value) == MODULE.build_plan(value)
    changed = request(); changed["target"]["version"] = "14"
    assert MODULE.build_plan(value)["request_sha256"] != MODULE.build_plan(changed)["request_sha256"]

def test_unpinned_source_revision_is_rejected():
    value = request(); value["source"]["revision"] = "main"
    assert any("source.revision" in e for e in MODULE.validate_request(value))

def test_unpinned_adapter_revision_is_rejected():
    value = request(); value["adapter"]["revision"] = "latest"
    assert any("adapter.revision" in e for e in MODULE.validate_request(value))

def test_adapter_class_mismatch_is_rejected():
    value = request(); value["adapter"]["supported_installation_classes"] = ["kernel"]
    assert any("does not declare support" in e for e in MODULE.validate_request(value))

def test_repository_credentials_and_query_strings_are_rejected():
    for url in ("https://user:token@github.com/example/tool", "https://github.com/example/tool?download=1", "https://github.com/example/tool#fragment"):
        value = request(); value["source"]["repository"] = url
        assert any("source.repository" in e for e in MODULE.validate_request(value))

def test_authorization_cannot_be_disabled():
    value = request(); value["authorization"]["required"] = False
    assert any("authorization.required" in e for e in MODULE.validate_request(value))

def test_unknown_top_level_fields_are_rejected():
    value = request(); value["execute"] = True
    assert any("unknown top-level properties" in e for e in MODULE.validate_request(value))

def test_json_schema_validates_request_and_rejects_unknown_properties():
    import json
    import jsonschema
    schema = json.loads((ROOT / "schemas" / "installation-request.schema.json").read_text(encoding="utf-8"))
    jsonschema.Draft202012Validator.check_schema(schema)
    validator = jsonschema.Draft202012Validator(schema)
    assert list(validator.iter_errors(request())) == []
    invalid = request()
    invalid["source"]["token"] = "must-not-be-accepted"
    assert list(validator.iter_errors(invalid))


def test_malformed_nested_types_fail_closed_without_crashing():
    value = request()
    value["target"]["installation_class"] = []
    assert MODULE.validate_request(value)
    value = request()
    value["adapter"]["supported_installation_classes"] = [{}]
    assert MODULE.validate_request(value)


def test_unknown_nested_properties_are_rejected():
    value = request()
    value["adapter"]["run"] = "shell"
    assert any("adapter has unknown properties" in e for e in MODULE.validate_request(value))
