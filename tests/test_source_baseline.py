import importlib.util
import json
import os
import subprocess
import sys
from pathlib import Path

MODULE_PATH = Path(__file__).resolve().parents[1] / "scripts" / "source-baseline.py"
SPEC = importlib.util.spec_from_file_location("source_baseline", MODULE_PATH)
baseline = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = baseline
SPEC.loader.exec_module(baseline)


def git(root, *args):
    subprocess.run(["git", "-C", str(root), *args], check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)


def repo(tmp_path):
    root = tmp_path / "repo"
    root.mkdir()
    git(root, "init", "-q")
    git(root, "config", "user.email", "tests@example.invalid")
    git(root, "config", "user.name", "Baseline Tests")
    (root / "tracked.txt").write_text("first\n", encoding="utf-8")
    (root / "gone.txt").write_text("remove me\n", encoding="utf-8")
    git(root, "add", "tracked.txt", "gone.txt")
    git(root, "commit", "-qm", "initial")
    return root


def test_baseline_is_deterministic_and_read_only(tmp_path):
    root = repo(tmp_path)
    before = (root / "tracked.txt").read_bytes()
    first = baseline.build_baseline(root)
    second = baseline.build_baseline(root)
    assert first["manifest_digest"] == second["manifest_digest"]
    assert first["complete"] is True
    assert (root / "tracked.txt").read_bytes() == before
    assert baseline.verify_manifest(first)


def test_compare_classifies_added_removed_and_modified_paths(tmp_path):
    root = repo(tmp_path)
    before = baseline.build_baseline(root)
    (root / "tracked.txt").write_text("changed\n", encoding="utf-8")
    (root / "added.txt").write_text("new\n", encoding="utf-8")
    git(root, "add", "tracked.txt", "added.txt")
    git(root, "rm", "gone.txt")
    git(root, "commit", "-qm", "change files")
    after = baseline.build_baseline(root)
    result = baseline.compare_baselines(before, after)
    statuses = {item["path"]: item["status"] for item in result["changes"]}
    assert statuses["tracked.txt"] == "modified"
    assert statuses["added.txt"] == "added"
    assert statuses["gone.txt"] == "removed"


def test_sensitive_paths_are_not_hashed_and_make_baseline_incomplete(tmp_path):
    root = repo(tmp_path)
    (root / ".env").write_text("TOKEN=do-not-export\n", encoding="utf-8")
    git(root, "add", ".env")
    git(root, "commit", "-qm", "add env")
    manifest = baseline.build_baseline(root)
    entry = next(item for item in manifest["entries"] if item["path"] == ".env")
    assert entry["kind"] == "sensitive_excluded"
    assert "sha256" not in entry
    assert "do-not-export" not in json.dumps(manifest)
    assert manifest["complete"] is False
    assert "sensitive_path_content_excluded:.env" in manifest["incompleteness_reasons"]


def test_sensitive_excluded_paths_are_unverified_not_unchanged(tmp_path):
    root = repo(tmp_path)
    secret = root / ".env"
    secret.write_text("TOKEN=first-value\\n", encoding="utf-8")
    git(root, "add", ".env")
    git(root, "commit", "-qm", "add excluded env")
    before = baseline.build_baseline(root)
    secret.write_text("TOKEN=second-value\\n", encoding="utf-8")
    git(root, "add", ".env")
    git(root, "commit", "-qm", "change excluded env")
    after = baseline.build_baseline(root)
    result = baseline.compare_baselines(before, after)
    statuses = {item["path"]: item["status"] for item in result["changes"]}
    assert statuses[".env"] == "unverified"
    assert result["complete"] is False
    assert result["status"] == "incomplete"


def test_symlink_target_is_hashed_without_following(tmp_path):
    root = repo(tmp_path)
    os.symlink("tracked.txt", root / "link.txt")
    git(root, "add", "link.txt")
    git(root, "commit", "-qm", "add symlink")
    manifest = baseline.build_baseline(root)
    entry = next(item for item in manifest["entries"] if item["path"] == "link.txt")
    assert entry["kind"] == "symlink"
    assert entry["sha256"] == baseline.sha256(b"tracked.txt")


def test_submodule_gitlink_is_recorded_without_recursive_claim(tmp_path):
    root = repo(tmp_path)
    git(root, "update-index", "--add", "--cacheinfo", "160000," + "a" * 40 + ",vendor/submodule")
    git(root, "commit", "-qm", "add gitlink")
    manifest = baseline.build_baseline(root)
    entry = next(item for item in manifest["entries"] if item["path"] == "vendor/submodule")
    assert entry["kind"] == "submodule"
    assert entry["git_object_id"] == "a" * 40


def test_lfs_pointer_marks_baseline_incomplete(tmp_path):
    root = repo(tmp_path)
    pointer = b"version https://git-lfs.github.com/spec/v1\noid sha256:" + b"b" * 64 + b"\nsize 10\n"
    (root / "large.bin").write_bytes(pointer)
    git(root, "add", "large.bin")
    git(root, "commit", "-qm", "add lfs pointer")
    manifest = baseline.build_baseline(root)
    entry = next(item for item in manifest["entries"] if item["path"] == "large.bin")
    assert entry["kind"] == "lfs_pointer"
    assert manifest["complete"] is False


def test_tampered_manifest_is_rejected(tmp_path):
    root = repo(tmp_path)
    manifest = baseline.build_baseline(root)
    manifest["entries"][0]["path"] = "tampered.txt"
    try:
        baseline.compare_baselines(manifest, baseline.build_baseline(root))
    except ValueError as exc:
        assert "digest verification" in str(exc)
    else:
        raise AssertionError("tampered manifest must be rejected")


def test_non_utf8_git_path_is_serialized_safely(tmp_path):
    root = repo(tmp_path)
    unusual = os.fsdecode(b"odd-\\xff.txt")
    (root / unusual).write_text("bytes path\n", encoding="utf-8")
    git(root, "add", unusual)
    git(root, "commit", "-qm", "add non utf8 path")
    manifest = baseline.build_baseline(root)
    assert baseline.verify_manifest(manifest)
    encoded = json.dumps(manifest, ensure_ascii=True)
    assert "odd-" in encoded


def test_tracked_worktree_drift_marks_commit_pinned_baseline_incomplete(tmp_path):
    root = repo(tmp_path)
    (root / "tracked.txt").write_text("uncommitted change\\n", encoding="utf-8")
    manifest = baseline.build_baseline(root)
    assert manifest["repository"]["commit_sha"] == git_output(root, "rev-parse", "HEAD")
    assert manifest["complete"] is False
    assert "tracked_worktree_or_index_differs_from_head" in manifest["incompleteness_reasons"]


def git_output(root, *args):
    return subprocess.run(
        ["git", "-C", str(root), *args],
        check=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    ).stdout.decode("ascii").strip()


def test_baseline_hashes_head_objects_not_mutable_worktree_or_index(tmp_path):
    root = repo(tmp_path)
    before = baseline.build_baseline(root)
    (root / "tracked.txt").write_text("replacement\\n", encoding="utf-8")
    git(root, "add", "tracked.txt")
    manifest = baseline.build_baseline(root)
    entry = next(item for item in manifest["entries"] if item["path"] == "tracked.txt")
    assert entry["sha256"] == baseline.sha256(b"first\\n")
    assert manifest["repository"]["commit_sha"] == before["repository"]["commit_sha"]
    assert manifest["source_scope"] == "git_head_tree_objects"
    assert manifest["complete"] is False
    assert "tracked_worktree_or_index_differs_from_head" in manifest["incompleteness_reasons"]


def test_head_tree_symlink_is_hashed_even_when_worktree_target_is_missing(tmp_path):
    root = repo(tmp_path)
    os.symlink("missing-target", root / "dangling-link")
    git(root, "add", "dangling-link")
    git(root, "commit", "-qm", "add dangling symlink")
    (root / "dangling-link").unlink()
    manifest = baseline.build_baseline(root)
    entry = next(item for item in manifest["entries"] if item["path"] == "dangling-link")
    assert entry["kind"] == "symlink"
    assert entry["sha256"] == baseline.sha256(b"missing-target")
    assert manifest["complete"] is False
