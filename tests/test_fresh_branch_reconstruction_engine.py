from __future__ import annotations

import importlib.util
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location(
    "fresh_branch_reconstruction_engine",
    ROOT / "scripts" / "fresh_branch_reconstruction_engine.py",
)
MODULE = importlib.util.module_from_spec(SPEC)
assert SPEC and SPEC.loader
sys.modules[SPEC.name] = MODULE
SPEC.loader.exec_module(MODULE)

BASE = "1" * 40
COMMIT = "2" * 40
HEAD = "3" * 40


def snapshot(**overrides):
    value = {
        "schema_version": 1,
        "reconstruction_id": "test-reconstruction-1",
        "observed_at": "2026-12-09T00:00:00Z",
        "repository": "owner/repo",
        "target_base": {
            "repository": "owner/repo",
            "ref": "main",
            "sha": "4" * 40,
            "exists": True,
            "protected": False,
        },
        "source": {
            "ref": "stale-feature",
            "base_sha": BASE,
            "head_sha": COMMIT,
            "complete": True,
            "commits": [{
                "sha": COMMIT,
                "parents": [BASE],
                "patch": {"path": "patches/0001-change.patch", "sha256": "a" * 64},
                "changed_paths": ["src/example.py"],
            }],
        },
        "incomplete_reasons": [],
    }
    value.update(overrides)
    return value


def test_valid_linear_history_produces_deterministic_plan_only():
    report = MODULE.build_plan(snapshot())
    assert report["status"] == "planned"
    assert report["actions"][0]["source_commit"] == COMMIT
    assert report["target_base"]["sha"] == "4" * 40
    assert report["read_only"] is True
    assert report["create_branch"] is False
    assert report["apply_patches"] is False
    assert report["push"] is False
    assert MODULE.build_plan(snapshot()) == report


def test_incomplete_inventory_blocks_all_actions():
    value = snapshot(incomplete_reasons=["commit page unavailable"])
    report = MODULE.build_plan(value)
    assert report["status"] == "blocked"
    assert report["actions"] == []


def test_merge_commit_and_discontinuous_chain_are_blocked():
    value = snapshot()
    value["source"]["commits"][0]["parents"] = [BASE, "5" * 40]
    report = MODULE.build_plan(value)
    assert report["status"] == "blocked"
    assert report["actions"] == []
    assert any("merge/root commit" in reason for reason in report["blockers"])


def test_missing_tail_commit_blocks_head_mismatch():
    value = snapshot()
    value["source"]["head_sha"] = HEAD
    report = MODULE.build_plan(value)
    assert report["status"] == "blocked"
    assert report["actions"] == []


def test_unsafe_patch_paths_are_rejected():
    for unsafe in ("../outside.patch", r"\absolute.patch", r"patches\..\outside.patch"):
        value = snapshot()
        value["source"]["commits"][0]["patch"]["path"] = unsafe
        try:
            MODULE.build_plan(value)
        except MODULE.ReconstructionError:
            pass
        else:
            raise AssertionError(f"unsafe patch path must be rejected: {unsafe}")


def test_unknown_target_protection_is_rejected_and_cross_repo_target_blocks():
    value = snapshot()
    value["target_base"]["protected"] = None
    try:
        MODULE.build_plan(value)
    except MODULE.ReconstructionError:
        pass
    else:
        raise AssertionError("unknown target protection must be rejected")
    value = snapshot()
    value["target_base"]["repository"] = "other/repo"
    assert MODULE.build_plan(value)["status"] == "blocked"


def test_protected_target_base_is_allowed_when_its_state_is_known():
    value = snapshot()
    value["target_base"]["protected"] = True
    assert MODULE.build_plan(value)["status"] == "planned"

def test_duplicate_commit_is_rejected():
    value = snapshot()
    first = value["source"]["commits"][0]
    value["source"]["commits"] = [first, first]
    value["source"]["head_sha"] = COMMIT
    try:
        MODULE.build_plan(value)
    except MODULE.ReconstructionError:
        pass
    else:
        raise AssertionError("duplicate source commits must be rejected")


def test_patch_verification_checks_digest_and_rejects_symlink(tmp_path):
    import hashlib
    patch = b"diff --git a/a b/a\\n"
    (tmp_path / "patches").mkdir()
    (tmp_path / "patches" / "0001-change.patch").write_bytes(patch)
    value = snapshot()
    value["source"]["commits"][0]["patch"]["sha256"] = hashlib.sha256(patch).hexdigest()
    assert MODULE.verify_patch_artifacts(value, tmp_path) == ["patches/0001-change.patch"]
    (tmp_path / "patches" / "link.patch").symlink_to(tmp_path / "patches" / "0001-change.patch")
    value["source"]["commits"][0]["patch"]["path"] = "patches/link.patch"
    try:
        MODULE.verify_patch_artifacts(value, tmp_path)
    except MODULE.ReconstructionError:
        pass
    else:
        raise AssertionError("symlink patch artifact must be rejected")


def test_empty_source_range_is_blocked():
    value = snapshot()
    value["source"]["base_sha"] = COMMIT
    assert MODULE.build_plan(value)["status"] == "blocked"
