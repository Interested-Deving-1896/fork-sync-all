from __future__ import annotations
import importlib.util
from pathlib import Path
import sys
ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("git_observation", ROOT / "scripts" / "git_observation.py")
MODULE = importlib.util.module_from_spec(SPEC)
assert SPEC and SPEC.loader
sys.modules[SPEC.name] = MODULE
SPEC.loader.exec_module(MODULE)

def branch(**overrides):
    value = {"schema_version": 1, "provider": "github", "repository": "owner/repo",
        "repository_id": 1234, "ref": "refs/heads/main", "observed_sha": "a"*40,
        "upstream_ref": "refs/heads/main", "upstream_sha": "b"*40,
        "worktree_state": "clean", "relationship": "identical",
        "observed_at": "2026-12-27T12:00:00Z"}
    value.update(overrides)
    return value

def inventory(*files, **overrides):
    value = {"schema_version": 1, "repository": "owner/repo", "base_sha": "a"*40,
        "head_sha": "b"*40, "complete": True, "files": list(files)}
    value.update(overrides)
    return value

def test_branch_observation_is_normalized_and_read_only():
    result = MODULE.validate_branch_observation(branch())
    assert result["repository_id"] == "1234" and result["observed_sha"] == "a"*40
    assert result["read_only"] is True and result["execution"] == "none"

def test_dirty_and_diverged_states_remain_observations():
    result = MODULE.validate_branch_observation(branch(worktree_state="dirty", relationship="diverged"))
    assert result["worktree_state"] == "dirty" and result["relationship"] == "diverged"
    assert result["execution"] == "none"

def test_missing_upstream_requires_explicit_classification():
    result = MODULE.validate_branch_observation(branch(upstream_ref=None, upstream_sha=None, relationship="no_upstream"))
    assert result["relationship"] == "no_upstream"

def test_unknown_provider_or_incomplete_ref_is_rejected():
    for bad in (branch(provider="unknown"), branch(ref="main")):
        try: MODULE.validate_branch_observation(bad)
        except MODULE.ObservationError: pass
        else: raise AssertionError("invalid branch observation must fail closed")

def test_upstream_ref_and_sha_must_be_paired():
    try: MODULE.validate_branch_observation(branch(upstream_sha=None))
    except MODULE.ObservationError: pass
    else: raise AssertionError("partial upstream identity must be rejected")

def test_changed_file_inventory_is_sorted_and_revision_pinned():
    result = MODULE.build_changed_file_inventory(inventory(
        {"filename":"z dir/file.txt","status":"modified"},
        {"filename":"new name.txt","status":"renamed","previous_filename":"old name.txt"},
        {"filename":"added.txt","status":"added"}))
    assert [x["filename"] for x in result["files"]] == ["added.txt","new name.txt","z dir/file.txt"]
    assert result["files"][1]["previous_filename"] == "old name.txt"
    assert result["base_sha"] != result["head_sha"] and result["read_only"] is True

def test_incomplete_diff_is_explicit():
    result = MODULE.build_changed_file_inventory(inventory(complete=False))
    assert result["status"] == "incomplete" and result["complete"] is False

def test_traversal_absolute_control_and_backslash_paths_are_rejected():
    for path in ("../outside","/absolute/path","a/../../b","folder\\..\\secret","bad\nname"):
        try: MODULE.build_changed_file_inventory(inventory({"filename":path,"status":"modified"}))
        except MODULE.ObservationError: pass
        else: raise AssertionError(f"unsafe path accepted: {path!r}")

def test_duplicate_paths_and_invalid_rename_pairs_are_rejected():
    cases = (inventory({"filename":"same.txt","status":"modified"},{"filename":"same.txt","status":"added"}),
        inventory({"filename":"same.txt","status":"renamed","previous_filename":"same.txt"}),
        inventory({"filename":"new.txt","status":"renamed"}))
    for bad in cases:
        try: MODULE.build_changed_file_inventory(bad)
        except MODULE.ObservationError: pass
        else: raise AssertionError("invalid inventory must be rejected")

def test_same_revision_and_unknown_status_are_rejected():
    for bad in (inventory(head_sha="a"*40), inventory({"filename":"x","status":"surprise"})):
        try: MODULE.build_changed_file_inventory(bad)
        except MODULE.ObservationError: pass
        else: raise AssertionError("invalid inventory must be rejected")

def test_sha_lengths_and_unhashable_states_are_rejected_cleanly():
    for bad in (
        branch(observed_sha="a"*41),
        branch(worktree_state=[]),
        branch(relationship={}),
    ):
        try:
            MODULE.validate_branch_observation(bad)
        except MODULE.ObservationError:
            pass
        else:
            raise AssertionError("malformed observation must fail closed")


def test_unhashable_file_status_is_rejected_cleanly():
    try:
        MODULE.build_changed_file_inventory(inventory({"filename":"file.txt","status":[]}))
    except MODULE.ObservationError:
        pass
    else:
        raise AssertionError("malformed file status must fail closed")

def webhook(**overrides):
    value = {
        "schema_version": 1, "provider": "github", "delivery_id": "delivery-123",
        "event_type": "push", "repository": "owner/repo", "repository_id": 1234,
        "ref": "refs/heads/main", "commit_sha": "a"*40,
        "event_timestamp": "2026-12-27T12:00:00Z", "signature_verified": True,
        "replayed": False, "allowlisted": True, "payload_sha256": "c"*64,
    }
    value.update(overrides)
    return value


def test_verified_webhook_envelope_is_evidence_only():
    result = MODULE.validate_webhook_envelope(webhook())
    assert result["status"] == "verified_envelope_only"
    assert result["signature_verified"] is True
    assert result["replayed"] is False and result["allowlisted"] is True
    assert result["read_only"] is True and result["execution"] == "none"


def test_webhook_rejects_unverified_replayed_disallowed_and_unknown_events():
    for bad in (
        webhook(signature_verified=False),
        webhook(replayed=True),
        webhook(allowlisted=False),
        webhook(event_type="workflow_run"),
    ):
        try:
            MODULE.validate_webhook_envelope(bad)
        except MODULE.ObservationError:
            pass
        else:
            raise AssertionError("unsafe webhook envelope must fail closed")


def test_webhook_requires_delivery_identity_and_digest():
    for bad in (webhook(delivery_id=""), webhook(payload_sha256="not-a-digest")):
        try:
            MODULE.validate_webhook_envelope(bad)
        except MODULE.ObservationError:
            pass
        else:
            raise AssertionError("malformed webhook envelope must fail closed")
