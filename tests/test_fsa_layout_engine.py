"""Tests for the canonical FSA layout contract and engine."""

import importlib.util
from pathlib import Path

SPEC = importlib.util.spec_from_file_location(
    "fsa_layout_engine", Path(__file__).parents[1] / "scripts" / "fsa-layout-engine.py"
)
ENGINE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(ENGINE)


def manifest():
    return {
        "schema_version": "1.0",
        "layout_id": "fsa.repository",
        "layout_version": "1.0.0",
        "vendor_identity": {
            "vendor_id": "fsa.vendor.fork-sync-all",
            "vendor_version": "1.0.0",
            "permanent": True,
            "authority": "Interested-Deving-1896/fork-sync-all",
            "relationship_types": ["fsa_managed", "fsa_mirrored", "fsa_imported", "fsa_template_consumer"],
            "semantics": "identity-and-provenance-only",
        },
        "roles": {name: {} for name in ("source", "mirror", "consumer")},
        "components": [
            {"id": "config", "path": "config", "required": True, "roles": ["source", "consumer"]},
            {"id": "api", "path": "fsa-api", "required": False, "roles": ["source"]},
        ],
    }


def test_checked_in_layout_manifest_is_valid():
    manifest_path = Path(__file__).parents[1] / "config" / "fsa-layout.yml"
    data = ENGINE.load_manifest(manifest_path)
    assert data["layout_id"] == "fsa.repository"
    assert data["vendor_identity"]["vendor_id"] == "fsa.vendor.fork-sync-all"
    assert data["vendor_identity"]["relationship_types"] == [
        "fsa_managed",
        "fsa_mirrored",
        "fsa_imported",
        "fsa_template_consumer",
    ]


def test_manifest_rejects_vendor_identity_substitution(tmp_path):
    data = manifest()
    data["vendor_identity"]["vendor_id"] = "other.vendor"
    path = tmp_path / "layout.yml"
    import yaml
    path.write_text(yaml.safe_dump(data), encoding="utf-8")
    try:
        ENGINE.load_manifest(path)
    except ValueError as exc:
        assert "canonical permanent FSA vendor identity" in str(exc)
    else:
        raise AssertionError("vendor identity substitution must be rejected")


def test_valid_required_component_and_optional_warning(tmp_path):
    (tmp_path / "config").mkdir()
    result = ENGINE.inspect_layout(tmp_path, manifest(), "source")
    assert result["valid"] is True
    assert result["components"][0]["status"] == "present"
    assert result["components"][1]["status"] == "optional-missing"
    assert result["warnings"]


def test_missing_required_component_fails(tmp_path):
    result = ENGINE.inspect_layout(tmp_path, manifest(), "consumer")
    assert result["valid"] is False
    assert "required component missing: config" in result["errors"]


def test_role_scopes_components(tmp_path):
    result = ENGINE.inspect_layout(tmp_path, manifest(), "consumer")
    assert [item["id"] for item in result["components"]] == ["config"]


def test_manifest_rejects_parent_traversal(tmp_path):
    path = tmp_path / "layout.yml"
    path.write_text(
        "schema_version: '1.0'\nvendor_identity: {vendor_id: fsa.vendor.fork-sync-all, vendor_version: '1.0.0', permanent: true, authority: Interested-Deving-1896/fork-sync-all, relationship_types: [fsa_managed, fsa_mirrored, fsa_imported, fsa_template_consumer], semantics: identity-and-provenance-only}\ncomponents:\n"
        "  - id: escape\n    path: ../outside\n"
        "    required: true\n    roles: [source]\n"
    )
    try:
        ENGINE.load_manifest(path)
    except ValueError as exc:
        assert "inside the repository" in str(exc)
    else:
        raise AssertionError("parent traversal must be rejected")


def test_manifest_rejects_duplicate_ids(tmp_path):
    path = tmp_path / "layout.yml"
    path.write_text(
        "schema_version: '1.0'\nvendor_identity: {vendor_id: fsa.vendor.fork-sync-all, vendor_version: '1.0.0', permanent: true, authority: Interested-Deving-1896/fork-sync-all, relationship_types: [fsa_managed, fsa_mirrored, fsa_imported, fsa_template_consumer], semantics: identity-and-provenance-only}\ncomponents:\n"
        "  - {id: same, path: one, required: true, roles: [source]}\n"
        "  - {id: same, path: two, required: false, roles: [source]}\n"
    )
    try:
        ENGINE.load_manifest(path)
    except ValueError as exc:
        assert "duplicate component id" in str(exc)
    else:
        raise AssertionError("duplicate ids must be rejected")
