"""Denial-path tests for the offline BDFS-to-Git-LFS planner.

These tests use only synthetic local files. They do not contact GitHub or Git LFS.
"""
import hashlib
import importlib.util
from pathlib import Path

import pytest

ENGINE_PATH = Path(__file__).resolve().parents[1] / "fsa-api/core/engines/bdfs_to_git_lfs/engine.py"
SPEC = importlib.util.spec_from_file_location("bdfs_to_git_lfs_engine", ENGINE_PATH)
ENGINE = importlib.util.module_from_spec(SPEC)
assert SPEC.loader is not None
SPEC.loader.exec_module(ENGINE)


def make_request(root: Path) -> dict:
    payload = root / "artifact.bin"
    payload.write_bytes(b"synthetic BDFS payload")
    digest = hashlib.sha256(payload.read_bytes()).hexdigest()
    return {
        "schema_version": "1.0.0",
        "artifact_id": "bdfs:sha256:" + "a" * 64,
        "manifest_sha256": "b" * 64,
        "source": {
            "repository": "owner/source",
            "commit": "c" * 40,
            "tree": "d" * 40,
        },
        "provenance": {
            "recipe_sha256": "e" * 64,
            "toolchain": "synthetic-toolchain",
            "build_id": "fixture-001",
        },
        "verification": {
            "status": "verified",
            "evidence_refs": ["fixture://verification/001"],
        },
        "destination": {
            "repository": "owner/destination",
            "path": "bdfs/artifacts/artifact.bin",
        },
        "artifact": {
            "path": "artifact.bin",
            "sha256": digest,
            "size_bytes": payload.stat().st_size,
        },
    }


def test_valid_plan_is_always_non_mutating(tmp_path):
    request = make_request(tmp_path)
    plan = ENGINE.validate_and_plan(request, tmp_path)
    assert plan["mode"] == "plan-only"
    assert plan["publication_enabled"] is False
    assert plan["publication_status"] == "blocked-not-authorized"
    assert plan["decision"] == "plan-only-review-required"
    assert plan["provider_quota_evidence"] == "not-inspected"
    assert plan["writes_performed"] == 0
    assert plan["pointer"].startswith("version https://git-lfs.github.com/spec/v1\\n")


@pytest.mark.parametrize("change", [
    lambda r: r.update(schema_version="2.0.0"),
    lambda r: r["source"].update(commit="not-an-object-id"),
    lambda r: r["provenance"].update(recipe_sha256="A" * 64),
    lambda r: r["verification"].update(status="unverified"),
    lambda r: r["verification"].update(evidence_refs=[]),
    lambda r: r["destination"].update(repository="not-a-repository"),
    lambda r: r["destination"].update(path="../escape"),
    lambda r: r["artifact"].update(sha256="0" * 64),
    lambda r: r["artifact"].update(size_bytes=0),
    lambda r: r["artifact"].update(size_bytes=True),
])
def test_invalid_metadata_is_rejected(tmp_path, change):
    request = make_request(tmp_path)
    change(request)
    with pytest.raises(ENGINE.AdmissionError):
        ENGINE.validate_and_plan(request, tmp_path)


def test_artifact_path_traversal_is_rejected(tmp_path):
    request = make_request(tmp_path)
    request["artifact"]["path"] = "../outside.bin"
    with pytest.raises(ENGINE.AdmissionError):
        ENGINE.validate_and_plan(request, tmp_path)


def test_symlink_artifact_is_rejected(tmp_path):
    request = make_request(tmp_path)
    source = tmp_path / "artifact.bin"
    link = tmp_path / "linked.bin"
    try:
        link.symlink_to(source)
    except (OSError, NotImplementedError):
        pytest.skip("symlinks are unavailable on this platform")
    request["artifact"]["path"] = "linked.bin"
    with pytest.raises(ENGINE.AdmissionError, match="symlinks"):
        ENGINE.validate_and_plan(request, tmp_path)


def test_size_mismatch_is_rejected(tmp_path):
    request = make_request(tmp_path)
    request["artifact"]["size_bytes"] += 1
    with pytest.raises(ENGINE.AdmissionError, match="do not match"):
        ENGINE.validate_and_plan(request, tmp_path)


def test_artifact_outside_root_is_rejected(tmp_path):
    root = tmp_path / "root"
    root.mkdir()
    outside = tmp_path / "outside.bin"
    outside.write_bytes(b"outside")
    request = make_request(root)
    request["artifact"]["path"] = "../outside.bin"
    with pytest.raises(ENGINE.AdmissionError):
        ENGINE.validate_and_plan(request, root)
