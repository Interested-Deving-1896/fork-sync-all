"""Offline contract tests for the read-only upstream tree import planner."""
import copy
import hashlib
import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from agnostic_upstream_tree_import import InputError, build_plan  # noqa: E402

SHA_A = "a" * 40
SHA_B = "b" * 40
SHA_C = "c" * 40


def snapshot(repository, commit, tree):
    return {
        "provider": "github",
        "repository": repository,
        "repository_id": f"github:{repository}",
        "ref": "refs/heads/main",
        "commit_sha": commit,
        "tree_sha": tree,
        "observed_at": "2026-12-27T00:00:00Z",
    }


def entry(path, blob=SHA_A, **overrides):
    value = {
        "path": path, "mode": "100644", "blob_sha": blob, "size": 12,
        "provenance": "verified", "license": "compatible", "security": "clear",
    }
    value.update(overrides)
    return value


def fixture():
    return {
        "schema_version": "fsa-upstream-tree-import-input/v1",
        "source": snapshot("upstream/project", SHA_A, SHA_B),
        "target": snapshot("downstream/project", SHA_C, SHA_A),
        "coverage": {"complete": True, "excluded_paths": []},
        "source_entries": [entry("new.txt")],
        "target_entries": [],
        "decisions": {"new.txt": {"disposition": "import", "rationale": "Reviewed additive file."}},
    }


def test_deterministic_plan_and_digest():
    data = fixture()
    first = build_plan(data)
    second = build_plan(copy.deepcopy(data))
    assert first == second
    assert first["plan_status"] == "reviewable"
    assert first["proposed_additive_import_paths"] == ["new.txt"]
    assert first["execution_authorized"] is False
    assert first["staging_enabled"] is False
    assert first["content_digest"] == hashlib.sha256(
        json.dumps({k: v for k, v in first.items() if k != "content_digest"},
                   sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()
    ).hexdigest()


def test_unreviewed_addition_is_deferred():
    data = fixture()
    data["decisions"] = {}
    plan = build_plan(data)
    assert plan["plan_status"] == "blocked"
    assert plan["changes"][0]["disposition"] == "defer"


def test_existing_different_target_content_cannot_be_imported():
    data = fixture()
    data["target_entries"] = [entry("new.txt", SHA_C)]
    data["decisions"]["new.txt"] = {"disposition": "import", "rationale": "Try replacement"}
    plan = build_plan(data)
    assert plan["changes"][0]["disposition"] == "reject"
    assert plan["proposed_additive_import_paths"] == []


def test_target_only_content_is_preserved():
    data = fixture()
    data["source_entries"] = []
    data["target_entries"] = [entry("keep.txt")]
    data["decisions"] = {}
    plan = build_plan(data)
    assert plan["changes"][0]["disposition"] == "reject"
    assert plan["changes"][0]["change_type"] == "removed-upstream"


@pytest.mark.parametrize("metadata", [
    {"provenance": "unknown"},
    {"license": "unknown"},
    {"license": "incompatible"},
    {"security": "unknown"},
    {"security": "blocked"},
])
def test_import_requires_provenance_license_and_security(metadata):
    data = fixture()
    data["source_entries"] = [entry("new.txt", **metadata)]
    plan = build_plan(data)
    assert plan["changes"][0]["disposition"] == "defer"
    assert plan["proposed_additive_import_paths"] == []


def test_incomplete_coverage_blocks_plan():
    data = fixture()
    data["coverage"]["complete"] = False
    plan = build_plan(data)
    assert plan["plan_status"] == "blocked"
    assert any(item["path"] == "*" for item in plan["blockers"])
    assert plan["proposed_additive_import_paths"] == []
    assert plan["changes"][0]["disposition"] == "defer"


def test_excluded_paths_block_plan():
    data = fixture()
    data["coverage"]["excluded_paths"] = ["vendor/"]
    plan = build_plan(data)
    assert plan["plan_status"] == "blocked"
    assert any("Excluded paths" in item["reason"] for item in plan["blockers"])
    assert plan["proposed_additive_import_paths"] == []
    assert plan["changes"][0]["disposition"] == "defer"


def test_duplicate_and_unsafe_paths_rejected():
    data = fixture()
    data["source_entries"] = [entry("same"), entry("same")]
    with pytest.raises(InputError, match="duplicate path"):
        build_plan(data)
    data["source_entries"] = [entry("../escape")]
    with pytest.raises(InputError, match="normalized"):
        build_plan(data)


def test_file_directory_and_casefold_collisions_rejected():
    data = fixture()
    data["source_entries"] = [entry("node"), entry("node/child")]
    with pytest.raises(InputError, match="file/directory path collision"):
        build_plan(data)
    data["source_entries"] = [entry("Readme"), entry("README")]
    with pytest.raises(InputError, match="case-folding path collision"):
        build_plan(data)


def test_cross_snapshot_file_directory_collision_rejected():
    data = fixture()
    data["source_entries"] = [entry("node")]
    data["target_entries"] = [entry("node/child")]
    with pytest.raises(InputError, match="source/target file-directory"):
        build_plan(data)


def test_already_present_requires_exact_blob_and_mode():
    data = fixture()
    data["decisions"]["new.txt"] = {"disposition": "already-present", "rationale": "Claimed equivalent"}
    plan = build_plan(data)
    assert plan["changes"][0]["disposition"] == "conflict"
    assert plan["plan_status"] == "blocked"


def test_decisions_for_unknown_paths_rejected():
    data = fixture()
    data["decisions"]["missing.txt"] = {"disposition": "import", "rationale": "Unknown"}
    with pytest.raises(InputError, match="unknown paths"):
        build_plan(data)


def test_noncanonical_git_object_sha_rejected():
    data = fixture()
    data["source"]["commit_sha"] = "a" * 41
    with pytest.raises(InputError, match="full 40- or 64-character"):
        build_plan(data)


def test_empty_inventory_with_incomplete_coverage_is_blocked():
    data = fixture()
    data["source_entries"] = []
    data["target_entries"] = []
    data["decisions"] = {}
    data["coverage"]["complete"] = False
    plan = build_plan(data)
    assert plan["plan_status"] == "blocked"


def test_cross_provider_requires_explicit_relationship():
    data = fixture()
    data["source"]["provider"] = "gitlab"
    with pytest.raises(InputError, match="cross-provider"):
        build_plan(data)
    data["cross_provider_relationship"] = "approved-adapter-mapping"
    assert build_plan(data)["plan_status"] == "reviewable"


def test_mode_only_change_is_not_silently_ignored():
    data = fixture()
    data["source_entries"] = [entry("same.txt", SHA_A, mode="100755")]
    data["target_entries"] = [entry("same.txt", SHA_A, mode="100644")]
    data["decisions"] = {}
    plan = build_plan(data)
    assert plan["changes"][0]["change_type"] == "modified"
    assert plan["changes"][0]["disposition"] == "conflict"


def test_exact_blob_and_mode_match_is_classified_unchanged():
    data = fixture()
    data["source_entries"] = [entry("same.txt")]
    data["target_entries"] = [entry("same.txt")]
    data["decisions"] = {}
    plan = build_plan(data)
    assert plan["changes"][0]["change_type"] == "unchanged"
    assert plan["changes"][0]["disposition"] == "already-present"


def test_cross_snapshot_casefold_file_directory_collision_rejected():
    data = fixture()
    data["source_entries"] = [entry("Foo")]
    data["target_entries"] = [entry("foo/child")]
    data["decisions"] = {}
    with pytest.raises(InputError, match="source/target file-directory"):
        build_plan(data)


@pytest.mark.parametrize("mode", ["120000", "160000"])
def test_symlink_and_gitlink_imports_are_deferred(mode):
    data = fixture()
    data["source_entries"] = [entry("new.txt", mode=mode)]
    plan = build_plan(data)
    assert plan["changes"][0]["disposition"] == "defer"
    assert "link/submodule review" in plan["changes"][0]["rationale"]


def test_cli_emits_plan_without_mutating_input(tmp_path):
    data = fixture()
    input_path = tmp_path / "input.json"
    output_path = tmp_path / "plan.json"
    original = json.dumps(data, sort_keys=True)
    input_path.write_text(original)
    result = subprocess.run(
        [sys.executable, str(ROOT / "scripts/agnostic_upstream_tree_import.py"),
         str(input_path), "--output", str(output_path)],
        capture_output=True, text=True, check=False,
    )
    assert result.returncode == 0, result.stderr
    assert input_path.read_text() == original
    plan = json.loads(output_path.read_text())
    assert plan["staging_enabled"] is False
