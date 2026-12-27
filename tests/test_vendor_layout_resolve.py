"""Tests for fail-closed resolution of Vendor Layout bindings."""
import json
import subprocess
import sys
from pathlib import Path

from conftest import REPO_ROOT


SCRIPT = Path(REPO_ROOT) / "scripts" / "vendor-layout-resolve.py"


def operation():
    return {
        "direction": "to_vendor",
        "layout_binding": {
            "vendor_id": "fsa.vendor.fork-sync-all",
            "layout_id": "fsa.repository",
            "schema_version": "1.0",
            "layout_version": "1.0.0",
            "relationship": "fsa_managed",
            "component_scope": ["scripts", "contracts"],
            "evidence_ref": "fixture:managed-scripts-contracts",
        },
        "authority": {"system": "fsa_canonical", "object_scope": ["repository:source"]},
    }


def manifest_text():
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


def registry():
    return {
        "schema_version": "1.0",
        "vendor_id": "fsa.vendor.fork-sync-all",
        "layout_id": "fsa.repository",
        "layout_version": "1.0.0",
        "records": [{
            "evidence_ref": "fixture:managed-scripts-contracts",
            "status": "verified",
            "relationship": "fsa_managed",
            "authority": "fsa_canonical",
            "component_scope": ["scripts", "contracts"],
            "reviewed_by": "fixture-only",
            "reviewed_at": "2026-01-01T00:00:00Z",
            "evidence_uri": "fixture://not-production-evidence",
        }],
    }


def run_resolver(tmp_path, op=None, reg=None, manifest=None):
    op_path = tmp_path / "operation.json"
    registry_path = tmp_path / "registry.json"
    manifest_path = tmp_path / "layout.yml"
    op_path.write_text(json.dumps(op if op is not None else operation()))
    registry_path.write_text(json.dumps(reg if reg is not None else registry()))
    manifest_path.write_text(manifest if manifest is not None else manifest_text())
    return subprocess.run(
        [sys.executable, str(SCRIPT), str(op_path),
         "--layout-manifest", str(manifest_path),
         "--evidence-registry", str(registry_path)],
        capture_output=True, text=True, cwd=REPO_ROOT,
    )


def test_resolves_verified_layout_binding_and_scope(tmp_path):
    result = run_resolver(tmp_path)
    assert result.returncode == 0, result.stderr
    assert "verified" in result.stdout


def test_rejects_unknown_component_scope(tmp_path):
    op = operation()
    op["layout_binding"]["component_scope"] = ["not-in-layout"]
    result = run_resolver(tmp_path, op=op)
    assert result.returncode == 1
    assert "not declared" in result.stderr


def test_rejects_manifest_version_mismatch(tmp_path):
    op = operation()
    op["layout_binding"]["layout_version"] = "2.0.0"
    result = run_resolver(tmp_path, op=op)
    assert result.returncode == 1
    assert "layout_version" in result.stderr


def test_rejects_missing_or_unverified_evidence(tmp_path):
    reg = registry()
    reg["records"][0]["status"] = "pending"
    result = run_resolver(tmp_path, reg=reg)
    assert result.returncode == 1
    assert "not marked verified" in result.stderr


def test_rejects_evidence_for_different_relationship(tmp_path):
    reg = registry()
    reg["records"][0]["relationship"] = "fsa_mirrored"
    result = run_resolver(tmp_path, reg=reg)
    assert result.returncode == 1
    assert "does not match" in result.stderr


def test_rejects_evidence_that_does_not_cover_scope(tmp_path):
    reg = registry()
    reg["records"][0]["component_scope"] = ["scripts"]
    result = run_resolver(tmp_path, reg=reg)
    assert result.returncode == 1
    assert "complete resolved component scope" in result.stderr


def test_rejects_duplicate_manifest_keys(tmp_path):
    manifest = manifest_text() + 'layout_version: "1.0.0"\n'
    result = run_resolver(tmp_path, manifest=manifest)
    assert result.returncode == 1
    assert "duplicate manifest key" in result.stderr


def test_rejects_duplicate_evidence_references(tmp_path):
    reg = registry()
    reg["records"].append(dict(reg["records"][0]))
    result = run_resolver(tmp_path, reg=reg)
    assert result.returncode == 1
    assert "exactly one registry record" in result.stderr


def test_rejects_authority_mismatch(tmp_path):
    op = operation()
    op["authority"]["system"] = "external_provider"
    result = run_resolver(tmp_path, op=op)
    assert result.returncode == 1
    assert "authority does not match" in result.stderr


def test_rejects_unsupported_yaml_merge_key(tmp_path):
    manifest = manifest_text() + "extra: &extra {x: y}\nmerged:\n  <<: *extra\n"
    result = run_resolver(tmp_path, manifest=manifest)
    assert result.returncode == 1
    assert "merge keys are not supported" in result.stderr


def test_rejects_timezone_free_evidence_timestamp(tmp_path):
    reg = registry()
    reg["records"][0]["reviewed_at"] = "2026-01-01T00:00:00"
    result = run_resolver(tmp_path, reg=reg)
    assert result.returncode == 1
    assert "timezone-aware timestamp" in result.stderr

def test_rejects_component_id_and_path_alias_in_scope(tmp_path):
    op = operation()
    op["layout_binding"]["component_scope"] = ["contracts", "schema"]
    result = run_resolver(tmp_path, op=op)
    assert result.returncode == 1
    assert "resolves more than once" in result.stderr


def test_rejects_duplicate_evidence_component_scope(tmp_path):
    reg = registry()
    reg["records"][0]["component_scope"] = ["scripts", "scripts", "contracts"]
    result = run_resolver(tmp_path, reg=reg)
    assert result.returncode == 1
    assert "contains duplicate component IDs" in result.stderr


def test_rejects_windows_drive_prefixed_component_path(tmp_path):
    manifest = manifest_text().replace("path: scripts", "path: C:/scripts")
    result = run_resolver(tmp_path, manifest=manifest)
    assert result.returncode == 1
    assert "canonical repository-relative path" in result.stderr

