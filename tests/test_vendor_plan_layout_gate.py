"""Integration tests proving the planner withholds output until Layout evidence resolves."""
import json

from conftest import run_validator


def valid_operation():
    return {
        "schema_version": "1.0",
        "operation_id": "op-layout-gate-0001",
        "idempotency_key": "layout-evidence-test-key-0001",
        "correlation_id": "layout-evidence-trace-0001",
        "direction": "to_vendor",
        "layout_binding": {
            "vendor_id": "fsa.vendor.fork-sync-all",
            "layout_id": "fsa.repository",
            "schema_version": "1.0",
            "layout_version": "1.0.0",
            "relationship": "fsa_managed",
            "component_scope": ["scripts", "schema"],
            "evidence_ref": "fixture:managed-scripts-contracts",
        },
        "provider": {
            "provider_id": "fixture-provider",
            "provider_type": "git",
            "capabilities": ["discover", "read", "export"],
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


def layout_manifest():
    return """\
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
"""


def evidence_registry(status="verified"):
    return {
        "schema_version": "1.0",
        "vendor_id": "fsa.vendor.fork-sync-all",
        "layout_id": "fsa.repository",
        "layout_version": "1.0.0",
        "records": [{
            "evidence_ref": "fixture:managed-scripts-contracts",
            "status": status,
            "relationship": "fsa_managed",
            "authority": "fsa_canonical",
            "component_scope": ["scripts", "contracts"],
            "reviewed_by": "fixture-only",
            "reviewed_at": "2026-01-01T00:00:00Z",
            "evidence_uri": "fixture://not-production-evidence",
        }],
    }


def run_gated_plan(tmp_path, status="verified"):
    operation_path = tmp_path / "operation.json"
    manifest_path = tmp_path / "layout.yml"
    registry_path = tmp_path / "evidence.json"
    operation_path.write_text(json.dumps(valid_operation()))
    manifest_path.write_text(layout_manifest())
    registry_path.write_text(json.dumps(evidence_registry(status)))
    return run_validator(
        "vendor-plan.py", str(operation_path), "--resolve-layout",
        "--layout-manifest", str(manifest_path),
        "--evidence-registry", str(registry_path),
    )


def test_planner_emits_plan_only_after_layout_evidence_resolves(tmp_path):
    code, output = run_gated_plan(tmp_path)
    assert code == 0, output
    plan = json.loads(output)
    assert plan["status"] == "planned"
    assert plan["dry_run"] is True
    assert plan["execution_enabled"] is False


def test_planner_withholds_plan_when_layout_evidence_is_unverified(tmp_path):
    code, output = run_gated_plan(tmp_path, status="pending")
    assert code == 1
    assert "plan withheld" in output
    assert "not marked verified" in output
    assert '"execution_enabled"' not in output


def test_layout_paths_without_explicit_resolution_flag_are_rejected(tmp_path):
    operation_path = tmp_path / "operation.json"
    operation_path.write_text(json.dumps(valid_operation()))
    code, output = run_validator(
        "vendor-plan.py", str(operation_path), "--layout-manifest", "layout.yml",
    )
    assert code == 2
    assert "--layout-manifest and --evidence-registry require --resolve-layout" in output
