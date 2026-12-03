"""Tests for the offline exact-scope authorization binding checker."""
import json
from datetime import datetime, timezone
from conftest import run_validator

from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "validate-exact-scope-authorization.py"
SPEC = spec_from_file_location("exact_scope_authorization", SCRIPT)
MODULE = module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


def valid_document():
    return {
        "schema_version": "1.0",
        "plan": {
            "operation_id": "op-123",
            "plan_digest": "sha256:" + "a" * 64,
            "requester": "operator-1",
            "provider": "github",
            "instance": "github.com",
            "targets": [{"kind": "repository", "id": "owner/repo", "revision": "abc1234"}],
            "operation": "workflow_dispatch",
            "inputs_digest": "sha256:" + "b" * 64,
            "source_revision": "abc1234",
            "credential_class": "github-app-installation",
            "allowed_side_effects": ["dispatch:workflow-x"],
            "expires_at": "2027-01-01T00:10:00Z",
        },
        "decision": {
            "decision_id": "decision-123",
            "authority": "global-authorization-gate-1011",
            "outcome": "approved",
            "operation_id": "op-123",
            "plan_digest": "sha256:" + "a" * 64,
            "requester": "operator-1",
            "provider": "github",
            "instance": "github.com",
            "targets": [{"kind": "repository", "id": "owner/repo", "revision": "abc1234"}],
            "operation": "workflow_dispatch",
            "inputs_digest": "sha256:" + "b" * 64,
            "source_revision": "abc1234",
            "credential_class": "github-app-installation",
            "allowed_side_effects": ["dispatch:workflow-x"],
            "issued_at": "2026-12-01T00:00:00Z",
            "expires_at": "2026-12-10T00:05:00Z",
            "nonce": "one-time-nonce-12345",
            "redacted": True,
        },
    }


def test_exact_matching_decision_is_only_structurally_matched():
    now = datetime(2026, 12, 1, 0, 1, tzinfo=timezone.utc)
    assert MODULE.validate_binding(valid_document(), now=now) == []


def test_plan_drift_rejected():
    document = valid_document()
    document["decision"]["plan_digest"] = "sha256:" + "c" * 64
    errors = MODULE.validate_binding(document, now=datetime(2026, 12, 1, 0, 1, tzinfo=timezone.utc))
    assert "scope_mismatch:plan_digest" in errors


def test_wrong_target_and_operation_rejected():
    document = valid_document()
    document["decision"]["targets"][0]["id"] = "owner/other"
    document["decision"]["operation"] = "repository_delete"
    errors = MODULE.validate_binding(document, now=datetime(2026, 12, 1, 0, 1, tzinfo=timezone.utc))
    assert "scope_mismatch:targets" in errors
    assert "scope_mismatch:operation" in errors


def test_wrong_authority_and_denial_rejected():
    document = valid_document()
    document["decision"]["authority"] = "caller"
    document["decision"]["outcome"] = "denied"
    errors = MODULE.validate_binding(document, now=datetime(2026, 12, 1, 0, 1, tzinfo=timezone.utc))
    assert "wrong_authority" in errors
    assert "decision_not_approved" in errors


def test_expired_or_not_yet_valid_decision_rejected():
    document = valid_document()
    document["decision"]["expires_at"] = "2026-11-30T23:59:00Z"
    errors = MODULE.validate_binding(document, now=datetime(2026, 12, 1, 0, 1, tzinfo=timezone.utc))
    assert "decision_expired" in errors
    document["decision"]["expires_at"] = "2026-12-01T00:05:00Z"
    document["decision"]["issued_at"] = "2026-12-01T00:02:00Z"
    errors = MODULE.validate_binding(document, now=datetime(2026, 12, 1, 0, 1, tzinfo=timezone.utc))
    assert "decision_not_yet_valid" in errors


def test_decision_cannot_outlive_plan():
    document = valid_document()
    document["decision"]["expires_at"] = "2026-12-01T00:20:00Z"
    document["plan"]["expires_at"] = "2026-12-01T00:10:00Z"
    errors = MODULE.validate_binding(document, now=datetime(2026, 12, 1, 0, 1, tzinfo=timezone.utc))
    assert "decision_outlives_plan" in errors


def test_missing_nonce_and_unredacted_decision_rejected():
    document = valid_document()
    document["decision"]["nonce"] = "short"
    document["decision"]["redacted"] = False
    errors = MODULE.validate_binding(document, now=datetime(2026, 12, 1, 0, 1, tzinfo=timezone.utc))
    assert "invalid_nonce" in errors
    assert "decision_not_redacted" in errors


def test_duplicate_side_effects_rejected():
    document = valid_document()
    document["plan"]["allowed_side_effects"] = ["dispatch:x", "dispatch:x"]
    document["decision"]["allowed_side_effects"] = ["dispatch:x", "dispatch:x"]
    errors = MODULE.validate_binding(document, now=datetime(2026, 12, 1, 0, 1, tzinfo=timezone.utc))
    assert "duplicate_plan_allowed_side_effects" in errors
    assert "duplicate_decision_allowed_side_effects" in errors


def test_cli_never_permits_execution(tmp_path):
    path = tmp_path / "binding.json"
    path.write_text(json.dumps(valid_document()))
    code, output = run_validator("validate-exact-scope-authorization.py", str(path))
    result = json.loads(output)
    assert code == 0
    assert result["binding_state"] == "matched_unverified_authority"
    assert result["authority_authentication"] == "not_performed"
    assert result["replay_check"] == "not_performed"
    assert result["execution_permitted"] is False
    assert result["protected_action_permitted"] is False
