"""Tests for the non-mutating vendor operation planner."""
import json
from conftest import run_validator


def valid_operation():
    return {
        "schema_version": "1.0",
        "operation_id": "op-test-0001",
        "idempotency_key": "test-idempotency-key-0001",
        "correlation_id": "trace-test-0001",
        "direction": "to_vendor",
        "layout_binding": {
            "vendor_id": "fsa.vendor.fork-sync-all",
            "layout_id": "fsa.repository",
            "schema_version": "1.0",
            "layout_version": "1.0.0",
            "relationship": "fsa_managed",
            "component_scope": ["scripts", "schema"],
            "evidence_ref": "fsa-layout-registry:fixture-managed",
        },
        "provider": {
            "provider_id": "example-forge",
            "provider_type": "git",
            "capabilities": ["discover", "read", "export"],
            "credential_ref": "actions-secret:VENDOR_TOKEN",
        },
        "source": {
            "platform": "github", "host": "github.com", "owner": "org",
            "repository": "source", "ref": "main", "object": "repository",
        },
        "destination": {
            "platform": "gitlab", "host": "gitlab.example.invalid", "owner": "team",
            "repository": "destination", "ref": "main", "object": "repository",
        },
        "authority": {"system": "fsa_canonical", "object_scope": ["repository:source"]},
        "ownership_policy": {
            "source_of_truth": "source", "allow_mutation": False,
            "approval_required": True, "conflict_strategy": "reject",
        },
        "requested_action": "plan_export",
        "dry_run": True,
        "planned_mutations": [{"kind": "create_ref", "ref": "main"}],
    }


def run_plan(tmp_path, operation, *extra):
    path = tmp_path / "operation.json"
    manifest = tmp_path / "layout.yml"
    registry = tmp_path / "evidence.json"
    path.write_text(json.dumps(operation))
    manifest.write_text("""
schema_version: "1.0"
layout_id: "fsa.repository"
layout_version: "1.0.0"
vendor_identity:
  vendor_id: "fsa.vendor.fork-sync-all"
  relationship_types: [fsa_managed, fsa_mirrored, fsa_imported, fsa_template_consumer]
components:
  - id: scripts
    path: scripts
    roles: [source, mirror]
  - id: contracts
    path: schema
    roles: [source, mirror, consumer]
""")
    registry.write_text(json.dumps({
        "schema_version": "1.0",
        "vendor_id": "fsa.vendor.fork-sync-all",
        "layout_id": "fsa.repository",
        "layout_version": "1.0.0",
        "records": [{
            "evidence_ref": "fsa-layout-registry:fixture-managed",
            "status": "verified",
            "relationship": "fsa_managed",
            "authority": "fsa_canonical",
            "component_scope": ["scripts", "contracts"],
            "reviewed_by": "fixture-only",
            "reviewed_at": "2026-01-01T00:00:00Z",
            "evidence_uri": "fixture://not-production-evidence",
        }],
    }))
    return run_validator(
        "vendor-plan.py", str(path),
        "--layout-manifest", str(manifest),
        "--evidence-registry", str(registry),
        *extra,
    )


def test_valid_operation_emits_non_executable_plan(tmp_path):
    code, output = run_plan(tmp_path, valid_operation())
    assert code == 0, output
    plan = json.loads(output)
    assert plan["status"] == "planned"
    assert plan["dry_run"] is True
    assert plan["execution_enabled"] is False
    assert plan["planned_mutation_count"] == 1


def test_rejects_non_dry_run_operation(tmp_path):
    operation = valid_operation()
    operation["dry_run"] = False
    code, output = run_plan(tmp_path, operation)
    assert code == 1
    assert "only dry_run=true" in output


def test_rejects_direction_action_mismatch(tmp_path):
    operation = valid_operation()
    operation["direction"] = "from_vendor"
    code, output = run_plan(tmp_path, operation)
    assert code == 1
    assert "not valid for direction" in output


def test_rejects_implicit_authority(tmp_path):
    operation = valid_operation()
    operation["authority"] = {"object_scope": ["repository:source"]}
    code, output = run_plan(tmp_path, operation)
    assert code == 1
    assert "authority.system" in output


def test_rejects_mutation_without_approval(tmp_path):
    operation = valid_operation()
    operation["ownership_policy"]["allow_mutation"] = True
    operation["ownership_policy"]["approval_required"] = False
    code, output = run_plan(tmp_path, operation)
    assert code == 1
    assert "approval_required must be true" in output


def test_rejects_raw_secret_fields(tmp_path):
    operation = valid_operation()
    operation["provider"]["access_token"] = "do-not-store"
    code, output = run_plan(tmp_path, operation)
    assert code == 1
    assert "raw credentials are forbidden" in output


def test_rejects_empty_object_scope(tmp_path):
    operation = valid_operation()
    operation["authority"]["object_scope"] = []
    code, output = run_plan(tmp_path, operation)
    assert code == 1
    assert "object_scope" in output


def test_missing_operation_file_fails_closed(tmp_path):
    code, output = run_validator(
        "vendor-plan.py", str(tmp_path / "missing.json"),
        "--layout-manifest", str(tmp_path / "layout.yml"),
        "--evidence-registry", str(tmp_path / "evidence.json"),
    )
    assert code == 2
    assert "cannot read operation" in output


def test_rejects_automatic_conflict_winner_strategies(tmp_path):
    for strategy in ("source_wins", "destination_wins"):
        operation = valid_operation()
        operation["ownership_policy"]["conflict_strategy"] = strategy
        code, output = run_plan(tmp_path, operation)
        assert code == 1
        assert "conflict_strategy is invalid" in output


def test_requires_approval_flag_even_for_read_only_plans(tmp_path):
    operation = valid_operation()
    operation["ownership_policy"]["approval_required"] = False
    code, output = run_plan(tmp_path, operation)
    assert code == 1
    assert "approval_required must be true" in output


def test_accepts_manual_review_conflict_strategy(tmp_path):
    operation = valid_operation()
    operation["ownership_policy"]["conflict_strategy"] = "manual_review"
    code, output = run_plan(tmp_path, operation)
    assert code == 0


def test_operation_schema_matches_fail_closed_policy_contract():
    from pathlib import Path

    schema_path = Path(__file__).resolve().parents[1] / "schema" / "vendor-operation.schema.json"
    schema = json.loads(schema_path.read_text())
    policy = schema["properties"]["ownership_policy"]["properties"]
    assert policy["approval_required"] == {"const": True}
    assert policy["conflict_strategy"]["enum"] == ["reject", "manual_review"]

 
def test_rejects_direction_not_allowed_by_layout_relationship(tmp_path):
    operation = valid_operation()
    operation["direction"] = "from_vendor"
    operation["requested_action"] = "plan_import"
    code, output = run_plan(tmp_path, operation)
    assert code == 1
    assert "incompatible with relationship 'fsa_managed'" in output


def test_rejects_layout_relationship_authority_mismatch(tmp_path):
    operation = valid_operation()
    operation["direction"] = "from_vendor"
    operation["requested_action"] = "plan_import"
    operation["layout_binding"]["relationship"] = "fsa_imported"
    operation["authority"]["system"] = "fsa_canonical"
    code, output = run_plan(tmp_path, operation)
    assert code == 1
    assert "must be 'external_provider'" in output


def test_rejects_unscoped_layout_binding(tmp_path):
    operation = valid_operation()
    operation["layout_binding"]["component_scope"] = []
    code, output = run_plan(tmp_path, operation)
    assert code == 1
    assert "component_scope must be a non-empty array" in output


def test_plan_preserves_layout_binding_identity(tmp_path):
    code, output = run_plan(tmp_path, valid_operation())
    assert code == 0
    plan = json.loads(output)
    assert plan["layout_binding"]["vendor_id"] == "fsa.vendor.fork-sync-all"
    assert plan["layout_binding"]["relationship"] == "fsa_managed"


def test_operation_schema_requires_layout_binding():
    from pathlib import Path

    schema_path = Path(__file__).resolve().parents[1] / "schema" / "vendor-operation.schema.json"
    schema = json.loads(schema_path.read_text())
    assert "layout_binding" in schema["required"]
    binding = schema["properties"]["layout_binding"]
    assert binding["properties"]["vendor_id"] == {"const": "fsa.vendor.fork-sync-all"}
    assert binding["properties"]["relationship"]["enum"] == [
        "fsa_managed", "fsa_mirrored", "fsa_imported", "fsa_template_consumer"
    ]
