from __future__ import annotations

import hashlib
import importlib.util
import os
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("afbre", ROOT / "scripts" / "fresh_branch_reconstruction_engine.py")
MODULE = importlib.util.module_from_spec(SPEC)
assert SPEC and SPEC.loader
sys.modules[SPEC.name] = MODULE
SPEC.loader.exec_module(MODULE)


def git(repo: Path, *args: str) -> str:
    return subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True, text=True).stdout.strip()


def make_repo(tmp_path: Path):
    repo = tmp_path / "repo"
    repo.mkdir()
    git(repo, "init", "-q")
    git(repo, "config", "user.name", "AFBRE tests")
    git(repo, "config", "user.email", "afbre-tests@example.invalid")
    git(repo, "remote", "add", "origin", "https://github.com/owner/repo.git")
    (repo / "base.txt").write_text("base\n")
    git(repo, "add", "base.txt")
    git(repo, "commit", "-qm", "base")
    base = git(repo, "rev-parse", "HEAD")
    git(repo, "branch", "main", base)
    git(repo, "checkout", "-qb", "feature/safe")
    (repo / "change.txt").write_text("change\n")
    git(repo, "add", "change.txt")
    git(repo, "commit", "-qm", "change")
    head = git(repo, "rev-parse", "HEAD")
    target = base
    patch = b"diff --git a/change.txt b/change.txt\n"
    patch_dir = tmp_path / "artifacts" / "patches"
    patch_dir.mkdir(parents=True)
    (patch_dir / "one.patch").write_bytes(patch)
    snapshot = {
        "schema_version": 1,
        "reconstruction_id": "test-1",
        "observed_at": "2027-01-01T00:00:00Z",
        "repository": "owner/repo",
        "target_base": {"repository": "owner/repo", "ref": "main", "sha": target, "exists": True, "protected": False},
        "source": {
            "ref": "feature/safe",
            "base_sha": base,
            "head_sha": head,
            "complete": True,
            "commits": [{
                "sha": head, "parents": [base],
                "patch": {"path": "patches/one.patch", "sha256": hashlib.sha256(patch).hexdigest(), "byte_length": len(patch)},
                "changed_paths": ["change.txt"],
            }],
        },
        "incomplete_reasons": [],
    }
    return repo, snapshot, tmp_path / "artifacts", base, head


def test_unverified_snapshot_is_blocked(tmp_path):
    repo, snapshot, _, _, _ = make_repo(tmp_path)
    report = MODULE.build_plan(snapshot)
    assert report["status"] == "blocked"
    assert report["actions"] == []
    assert any("independent local Git" in item for item in report["blockers"])


def test_git_inspection_authenticates_repository_objects_and_parent_chain(tmp_path):
    repo, snapshot, artifacts, base, head = make_repo(tmp_path)
    evidence = MODULE.verify_git_evidence(snapshot, repo)
    report = MODULE.build_plan(snapshot, evidence)
    assert report["status"] == "planned"
    assert report["git_evidence"]["verified_commits"] == [head]
    assert MODULE.verify_patch_artifacts(snapshot, artifacts, evidence) == ["patches/one.patch"]


def test_git_replacement_refs_cannot_forge_parent_evidence(tmp_path):
    repo, snapshot, _, _, head = make_repo(tmp_path)
    base = snapshot["source"]["base_sha"]
    git(repo, "replace", head, base)
    evidence = MODULE.verify_git_evidence(snapshot, repo)
    assert evidence["verified_commits"] == [head]


def test_git_parent_mismatch_is_rejected(tmp_path):
    repo, snapshot, _, _, _ = make_repo(tmp_path)
    snapshot["source"]["commits"][0]["parents"] = ["f" * 40]
    try:
        MODULE.verify_git_evidence(snapshot, repo)
    except MODULE.ReconstructionError as exc:
        assert "parent evidence mismatch" in str(exc)
    else:
        raise AssertionError("caller-supplied parent list must not override Git objects")


def test_repository_origin_mismatch_is_rejected(tmp_path):
    repo, snapshot, _, _, _ = make_repo(tmp_path)
    git(repo, "remote", "set-url", "origin", "https://github.com/other/repo.git")
    try:
        MODULE.verify_git_evidence(snapshot, repo)
    except MODULE.ReconstructionError as exc:
        assert "origin remote" in str(exc)
    else:
        raise AssertionError("repository identity must match inspected origin")


def test_windows_drive_unc_and_backslash_paths_are_rejected():
    for value in ("C:/outside.patch", r"C:\outside.patch", "C:outside.patch",
                  r"\\server\share\file.patch", r"patches\..\outside.patch", "../outside.patch"):
        try:
            MODULE._safe_relative_path(value, "test.path")
        except MODULE.ReconstructionError:
            pass
        else:
            raise AssertionError(f"unsafe path accepted: {value!r}")


def test_git_ref_validation_rejects_invalid_refs():
    for value in ("../main", "refs//heads/x", "main.lock", "a..b", "a@{b", "bad ref", "-option", "x/.."):
        try:
            MODULE._git_ref(value, "test.ref")
        except MODULE.ReconstructionError:
            pass
        else:
            raise AssertionError(f"invalid Git ref accepted: {value!r}")


def test_repository_identity_validates_components():
    for value in ("owner/../repo", "../repo", "owner/name/extra", "bad owner/repo", "owner/."):
        try:
            MODULE._repository(value, "test.repository")
        except MODULE.ReconstructionError:
            pass
        else:
            raise AssertionError(f"invalid repository identity accepted: {value!r}")


def test_artifact_open_rejects_symlink_and_hashes_open_descriptor(tmp_path):
    repo, snapshot, artifacts, _, _ = make_repo(tmp_path)
    evidence = MODULE.verify_git_evidence(snapshot, repo)
    target = artifacts / "patches" / "one.patch"
    link = artifacts / "patches" / "link.patch"
    link.symlink_to(target)
    snapshot["source"]["commits"][0]["patch"]["path"] = "patches/link.patch"
    try:
        MODULE.verify_patch_artifacts(snapshot, artifacts, evidence)
    except MODULE.ReconstructionError:
        pass
    else:
        raise AssertionError("symlink artifact must be rejected")


def test_artifact_digest_mismatch_is_rejected(tmp_path):
    repo, snapshot, artifacts, _, _ = make_repo(tmp_path)
    evidence = MODULE.verify_git_evidence(snapshot, repo)
    (artifacts / "patches" / "one.patch").write_bytes(b"x" * len(b"diff --git a/change.txt b/change.txt\n"))
    try:
        MODULE.verify_patch_artifacts(snapshot, artifacts, evidence)
    except MODULE.ReconstructionError as exc:
        assert "digest mismatch" in str(exc)
    else:
        raise AssertionError("tampered artifact must be rejected")


def test_artifact_byte_length_mismatch_is_rejected(tmp_path):
    repo, snapshot, artifacts, _, _ = make_repo(tmp_path)
    evidence = MODULE.verify_git_evidence(snapshot, repo)
    snapshot["source"]["commits"][0]["patch"]["byte_length"] += 1
    try:
        MODULE.verify_patch_artifacts(snapshot, artifacts, evidence)
    except MODULE.ReconstructionError as exc:
        assert "byte-length mismatch" in str(exc)
    else:
        raise AssertionError("artifact with mismatched pinned byte length must be rejected")
