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
        "authority": "Interested-Deving-1896/fork-sync-all",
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
    data = manifest()
    data["components"][0]["path"] = "../outside"
    import yaml
    path = tmp_path / "layout.yml"
    path.write_text(yaml.safe_dump(data), encoding="utf-8")
    try:
        ENGINE.load_manifest(path)
    except ValueError as exc:
        assert "canonical POSIX separators" in str(exc)
    else:
        raise AssertionError("parent traversal must be rejected")


def test_manifest_rejects_duplicate_ids(tmp_path):
    data = manifest()
    data["components"].append({
        "id": "config", "path": "other", "required": False, "roles": ["source"]
    })
    import yaml
    path = tmp_path / "layout.yml"
    path.write_text(yaml.safe_dump(data), encoding="utf-8")
    try:
        ENGINE.load_manifest(path)
    except ValueError as exc:
        assert "duplicate component id" in str(exc)
    else:
        raise AssertionError("duplicate ids must be rejected")


def test_manifest_rejects_duplicate_yaml_mapping_keys(tmp_path):
    path = tmp_path / "layout.yml"
    path.write_text("schema_version: '1.0'\nschema_version: '1.0'\n", encoding="utf-8")
    try:
        ENGINE.load_manifest(path)
    except ValueError as exc:
        assert "duplicate key" in str(exc)
    else:
        raise AssertionError("duplicate YAML mapping keys must be rejected")


def test_manifest_rejects_duplicate_relationship_types(tmp_path):
    data = manifest()
    data["vendor_identity"]["relationship_types"].append("fsa_managed")
    import yaml
    path = tmp_path / "layout.yml"
    path.write_text(yaml.safe_dump(data), encoding="utf-8")
    try:
        ENGINE.load_manifest(path)
    except ValueError as exc:
        assert "relationship classes" in str(exc)
    else:
        raise AssertionError("duplicate relationship types must be rejected")


def test_manifest_rejects_duplicate_component_paths(tmp_path):
    data = manifest()
    data["components"].append({
        "id": "config-copy", "path": "config", "required": False, "roles": ["source"]
    })
    import yaml
    path = tmp_path / "layout.yml"
    path.write_text(yaml.safe_dump(data), encoding="utf-8")
    try:
        ENGINE.load_manifest(path)
    except ValueError as exc:
        assert "duplicate component path" in str(exc)
    else:
        raise AssertionError("duplicate component paths must be rejected")


def test_manifest_rejects_undeclared_component_roles(tmp_path):
    data = manifest()
    data["components"][0]["roles"] = ["unknown"]
    import yaml
    path = tmp_path / "layout.yml"
    path.write_text(yaml.safe_dump(data), encoding="utf-8")
    try:
        ENGINE.load_manifest(path)
    except ValueError as exc:
        assert "unique declared roles" in str(exc)
    else:
        raise AssertionError("undeclared component roles must be rejected")


def test_manifest_rejects_windows_drive_prefixed_component_path(tmp_path):
    data = manifest()
    data["components"][0]["path"] = "C:/outside"
    import yaml
    path = tmp_path / "layout.yml"
    path.write_text(yaml.safe_dump(data), encoding="utf-8")
    try:
        ENGINE.load_manifest(path)
    except ValueError as exc:
        assert "canonical POSIX separators" in str(exc)
    else:
        raise AssertionError("Windows drive-prefixed paths must be rejected")


def test_inspection_rejects_symlink_escape(tmp_path):
    root = tmp_path / "repo"
    outside = tmp_path / "outside"
    root.mkdir()
    outside.mkdir()
    try:
        (root / "config").symlink_to(outside, target_is_directory=True)
    except (OSError, NotImplementedError):
        return
    try:
        ENGINE.inspect_layout(root, manifest(), "consumer")
    except ValueError as exc:
        assert "escapes repository root" in str(exc)
    else:
        raise AssertionError("component symlink escape must be rejected")


def test_optional_fsa_ai_component_is_declared_and_owned():
    manifest_path = Path(__file__).parents[1] / "config" / "fsa-layout.yml"
    data = ENGINE.load_manifest(manifest_path)
    ai = next(item for item in data["components"] if item["id"] == "ai")
    assert ai["path"] == "fsa-ai"
    assert ai["required"] is False
    assert ai["roles"] == ["source", "mirror"]
    assert data["ownership"]["ai_contract"] == "FSA-AI"


def test_absent_optional_fsa_ai_component_does_not_invalidate_layout(tmp_path):
    manifest_path = Path(__file__).parents[1] / "config" / "fsa-layout.yml"
    data = ENGINE.load_manifest(manifest_path)
    for component in data["components"]:
        if component["required"]:
            (tmp_path / component["path"]).mkdir(parents=True, exist_ok=True)
    result = ENGINE.inspect_layout(tmp_path, data, "source")
    ai = next(item for item in result["components"] if item["id"] == "ai")
    assert result["valid"] is True
    assert ai["status"] == "optional-missing"
    assert "optional component absent: fsa-ai" in result["warnings"]
