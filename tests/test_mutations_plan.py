"""Tests for the inert FSA Mutations Engine planner."""
import json
from conftest import run_validator


def valid_request():
    return {
        "schema_version": "1.0",
        "operation_id": "op-test-0001",
        "idempotency_key": "test-idempotency-key-0001",
        "correlation_id": "trace-test-0001",
        "requester": "test-operator",
        "owner_engine": "readme-engine",
        "provider": "github",
        "operation": "publish_documentation",
        "targets": [{"kind": "repository_file", "id": "org/repo:README.md", "version": "main"}],
        "inputs": {"content_digest": "sha256:" + "a" * 64},
        "dry_run": True,
    }


def run_plan(tmp_path, request, *extra):
    path = tmp_path / "request.json"
    path.write_text(json.dumps(request))
    return run_validator("mutations-plan.py", str(path), *extra)


def test_valid_request_emits_inert_deterministic_plan(tmp_path):
    code, output = run_plan(tmp_path, valid_request())
    assert code == 0
    plan = json.loads(output)
    assert plan["status"] == "planned"
    assert plan["dry_run"] is True
    assert plan["execution_enabled"] is False
    assert plan["authorization"]["status"] == "not_requested"
    assert plan["side_effects"] == {
        "provider_writes": False, "credential_access": False, "network_access": False
    }
    assert plan["plan_digest"].startswith("sha256:")


def test_plan_digest_is_stable(tmp_path):
    request = valid_request()
    _, first = run_plan(tmp_path, request)
    _, second = run_plan(tmp_path, request)
    assert json.loads(first)["plan_digest"] == json.loads(second)["plan_digest"]


def test_rejects_execution_mode(tmp_path):
    request = valid_request()
    request["dry_run"] = False
    code, output = run_plan(tmp_path, request)
    assert code == 1
    assert "only dry_run=true" in output


def test_rejects_missing_exact_target(tmp_path):
    request = valid_request()
    request["targets"] = [{"kind": "repository_file"}]
    code, output = run_plan(tmp_path, request)
    assert code == 1
    assert "kind and id" in output


def test_rejects_empty_target_set(tmp_path):
    request = valid_request()
    request["targets"] = []
    code, output = run_plan(tmp_path, request)
    assert code == 1
    assert "non-empty array" in output


def test_rejects_raw_secret_fields(tmp_path):
    request = valid_request()
    request["inputs"]["access_token"] = "must-not-be-present"
    code, output = run_plan(tmp_path, request)
    assert code == 1
    assert "raw credentials are forbidden" in output


def test_rejects_missing_idempotency_key(tmp_path):
    request = valid_request()
    del request["idempotency_key"]
    code, output = run_plan(tmp_path, request)
    assert code == 1
    assert "idempotency_key" in output


def test_missing_request_fails_closed(tmp_path):
    code, output = run_validator("mutations-plan.py", str(tmp_path / "missing.json"))
    assert code == 2
    assert "cannot read request" in output
