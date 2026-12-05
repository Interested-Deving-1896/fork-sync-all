"""Tests for the read-only fleet migration registry assessment."""
import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "fleet_migration_assessment.py"


def write(path, text):
    path.write_text(text, encoding="utf-8")
    return path


def run(tmp_path, manifest, consumers, *extra):
    m = write(tmp_path / "manifest.yml", manifest)
    c = write(tmp_path / "consumers.yml", consumers)
    result = subprocess.run(
        [sys.executable, str(SCRIPT), "--manifest", str(m), "--consumers", str(c),
         "--source-revision", "abc123", *extra],
        text=True, capture_output=True, check=False,
    )
    return result


def base_manifest():
    return "profiles:\n  full:\n    description: All files\n  minimal:\n    description: Core files\n"


def test_reports_registry_only_and_never_claims_live_target_verification(tmp_path):
    consumers = (
        "consumers:\n"
        "  - name: managed-repo\n"
        "    profile: minimal\n"
        "  - name: protected-repo\n"
        "    tier: protected\n"
        "  - name: delegated-repo\n"
        "    tier: delegated\n"
        "    delegated_to: owner/publisher\n"
        "  - name: paused-repo\n"
        "    disabled: true\n"
    )
    result = run(tmp_path, base_manifest(), consumers)
    assert result.returncode == 0, result.stderr
    report = json.loads(result.stdout)
    assert report["source_revision"] == "abc123"
    assert report["inventory_scope"] == "registry_only"
    assert report["assessment_state"] == "partial"
    assert report["coverage"]["registered_consumers"] == 4
    assert report["coverage"]["target_revision_checks"] == 0
    by_name = {item["name"]: item for item in report["consumers"]}
    assert by_name["managed-repo"]["position"] == "assessment_pending"
    assert by_name["protected-repo"]["position"] == "protected"
    assert by_name["delegated-repo"]["position"] == "delegated"
    assert by_name["paused-repo"]["position"] == "excluded"
    for item in report["consumers"]:
        assert item["target_existence"] == "not_checked"
        assert item["target_access"] == "not_checked"
        assert item["target_revision"] == "not_checked"
        assert item["template_conformance"] == "not_assessed"


def test_does_not_copy_unrecognized_or_secret_like_config_fields(tmp_path):
    consumers = (
        "consumers:\n  - name: managed-repo\n"
        "    profile: full\n"
        "    api_token: DO_NOT_LEAK_THIS_SENTINEL\n"
    )
    result = run(tmp_path, base_manifest(), consumers)
    assert result.returncode == 0, result.stderr
    assert "DO_NOT_LEAK_THIS_SENTINEL" not in result.stdout
    report = json.loads(result.stdout)
    assert report["warnings"]


def test_invalid_profile_fails_closed_without_emitting_report(tmp_path):
    result = run(
        tmp_path, base_manifest(),
        "consumers:\n  - name: bad-repo\n    profile: missing-profile\n",
    )
    assert result.returncode == 1
    assert result.stdout == ""
    assert "not defined" in result.stderr


def test_output_file_is_written_with_revision_pinned_report(tmp_path):
    output = tmp_path / "reports" / "assessment.json"
    result = run(tmp_path, base_manifest(), "consumers:\n  - name: repo-a\n", "--output", str(output))
    assert result.returncode == 0, result.stderr
    report = json.loads(output.read_text(encoding="utf-8"))
    assert report["source_revision"] == "abc123"
    assert report["coverage"]["consumer_repository_writes"] == 0
