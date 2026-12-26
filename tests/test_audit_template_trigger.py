"""Tests for the offline template trigger/manifest contract auditor."""
import importlib.util
from pathlib import Path

MODULE_PATH = Path(__file__).parents[1] / "scripts" / "audit-template-trigger.py"
SPEC = importlib.util.spec_from_file_location("audit_template_trigger", MODULE_PATH)
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


def test_literal_manifest_sources_must_match_push_filters():
    manifest = {"profiles": {
        "infra": {"include": [".github/workflows/ci.yml", "scripts/release.sh"]},
        "mapped": {"include": ["assets/template.yml:.github/workflows/generated.yml"]},
    }}
    result = MODULE.audit(manifest, [".github/workflows/**"])
    assert result["uncovered"] == [
        {"profile": "infra", "path": "scripts/release.sh"},
        {"profile": "mapped", "path": "assets/template.yml"},
    ]


def test_broad_profile_is_reported_as_unbounded():
    result = MODULE.audit({"profiles": {"full": {"include": []}}}, ["README.md"])
    assert result["unbounded_profiles"] == ["full"]
    assert result["uncovered"] == []


def test_manifest_globs_are_reported_as_unverified():
    result = MODULE.audit(
        {"profiles": {"wild": {"include": ["scripts/**/*.sh"]}}},
        [".github/workflows/**"],
    )
    assert result["unverified_globs"] == [
        {"profile": "wild", "pattern": "scripts/**/*.sh"}
    ]


def test_yaml_boolean_on_key_is_supported():
    workflow = {True: {"push": {"paths": ["scripts/**"]}}}
    assert MODULE.workflow_push_paths(workflow) == ["scripts/**"]


def test_missing_profiles_is_rejected():
    try:
        MODULE.audit({}, [])
    except ValueError as exc:
        assert "profiles" in str(exc)
    else:
        raise AssertionError("expected invalid manifest to fail closed")
