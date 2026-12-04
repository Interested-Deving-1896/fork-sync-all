"""Offline tests for the guarded force-update planner."""
from __future__ import annotations

import importlib.util
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location(
    "force_update_plan", ROOT / "scripts" / "force_update_plan.py"
)
MODULE = importlib.util.module_from_spec(SPEC)
assert SPEC and SPEC.loader
SPEC.loader.exec_module(MODULE)


def snapshot(**overrides):
    value = {
        "provider": "github",
        "repository": "owner/repo",
        "source_ref": "refs/heads/source",
        "target_ref": "refs/heads/target",
        "source_sha": "c" * 40,
        "target_sha": "b" * 40,
        "expected_target_sha": "b" * 40,
        "merge_base_sha": "b" * 40,
        "mode": "fast_forward_only",
        "inventory_complete": True,
        "provider_supported": True,
        "target_protected": False,
    }
    value.update(overrides)
    return value


def test_fast_forward_is_read_only_and_never_executes():
    result = MODULE.plan_update(snapshot())
    assert result["state"] == "fast_forward"
    assert result["read_only"] is True
    assert result["execution_performed"] is False


def test_identical_refs_are_already_current():
    result = MODULE.plan_update(snapshot(source_sha="b" * 40, merge_base_sha="b" * 40))
    assert result["state"] == "already_current"


def test_source_behind_does_not_move_target_backwards():
    result = MODULE.plan_update(snapshot(source_sha="a" * 40, merge_base_sha="a" * 40))
    assert result["state"] == "source_behind"


def test_divergence_requires_rewrite_mode_and_checkpoint_authorization():
    result = MODULE.plan_update(snapshot(merge_base_sha="a" * 40))
    assert result["state"] == "diverged"
    assert any("fast-forward-only" in item for item in result["required_conditions"])
    candidate = MODULE.plan_update(snapshot(
        merge_base_sha="a" * 40, mode="history_rewrite",
        checkpoint_ref="refs/backup/pre-update",
        authorization_ref="fsa-op-12345678",
    ))
    assert candidate["state"] == "rewrite_review_required"
    assert candidate["execution_performed"] is False


def test_stale_expected_head_fails_closed():
    result = MODULE.plan_update(snapshot(expected_target_sha="d" * 40))
    assert result["state"] == "stale"


def test_protected_target_is_blocked():
    result = MODULE.plan_update(snapshot(target_protected=True))
    assert result["state"] == "blocked"


def test_incomplete_or_unsupported_provider_fails_closed():
    assert MODULE.plan_update(snapshot(inventory_complete=False))["state"] == "incomplete"
    assert MODULE.plan_update(snapshot(provider_supported=False))["state"] == "unsupported"


def test_unknown_merge_base_blocks_non_identical_update():
    result = MODULE.plan_update(snapshot(merge_base_sha=None))
    assert result["state"] == "blocked"


def test_invalid_mode_is_rejected():
    result = MODULE.plan_update(snapshot(mode="force"))
    assert result["state"] == "invalid"
