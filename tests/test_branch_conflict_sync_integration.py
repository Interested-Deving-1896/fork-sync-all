from __future__ import annotations

import importlib.util
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]


def load_module(name: str, path: str):
    spec = importlib.util.spec_from_file_location(name, ROOT / path)
    module = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


SYNC = load_module("branch_sync_engine_integration", "scripts/branch_sync_engine.py")
CONFLICT = load_module("branch_conflict_management_integration", "scripts/branch_conflict_management.py")
HANDOFF = load_module("branch_conflict_sync_handoff", "scripts/branch_conflict_sync_integration.py")


def sync_snapshot(*, incomplete_reasons=None):
    return {
        "schema_version": 1,
        "repository": "owner/repo",
        "snapshot_id": "integration-fixture-1",
        "observed_at": "2026-12-27T20:00:00Z",
        "incomplete_reasons": list(incomplete_reasons or []),
        "pull_requests": [{
            "number": 42,
            "state": "open",
            "draft": False,
            "base_repo": "owner/repo",
            "base_ref": "refs/heads/main",
            "base_sha": "a" * 40,
            "head_repo": "owner/repo",
            "head_ref": "refs/heads/feature",
            "head_sha": "b" * 40,
            "base_ahead_by": 2,
            "head_ahead_by": 1,
            "comparison_consistent": True,
            "base_ref_exists": True,
            "head_ref_exists": True,
            "protected": False,
            "mergeable_state": "clean",
        }],
    }


def conflict_evidence(*, complete=True, base_sha=None, head_sha=None):
    return {
        "schema_version": 1,
        "provider": "github",
        "repository": "owner/repo",
        "base_ref": "refs/heads/main",
        "head_ref": "refs/heads/feature",
        "base_sha": base_sha or "a" * 40,
        "head_sha": head_sha or "b" * 40,
        "merge_base_sha": "c" * 40,
        "operation": "merge",
        "complete": complete,
        "conflicts": [{
            "path": "src/app.py",
            "kind": "content",
            "stages": ["ours", "theirs"],
        }],
    }


def test_diverged_sync_plan_hands_off_only_to_revision_matched_conflict_evidence():
    sync_report = SYNC.build_plan(sync_snapshot())
    branch = sync_report["plans"][0]
    conflict_report = CONFLICT.build_plan(conflict_evidence())

    assert branch["relationship"] == "diverged"
    assert branch["status"] == "conflict_review"
    assert branch["operation"] == "manual_review"
    assert sync_report["execution"] == "none"
    assert sync_report["force_push"] is False
    assert sync_report["pr_merge"] is False

    handoff = HANDOFF.assess_handoff(branch, conflict_report)
    assert handoff["status"] == "human_review_ready"
    assert handoff["human_review_required"] is True
    assert handoff["read_only"] is True
    assert handoff["execution"] == "none"
    assert handoff["resolution_applied"] is False
    assert handoff["branch_update"] is False
    assert handoff["merge"] is False
    assert handoff["rebase"] is False
    assert handoff["force_push"] is False
    assert handoff["mirror_propagation"] is False


def test_incomplete_sync_inventory_cannot_be_overridden_by_conflict_evidence():
    sync_report = SYNC.build_plan(sync_snapshot(incomplete_reasons=["comparison page unavailable"]))
    branch = sync_report["plans"][0]
    conflict_report = CONFLICT.build_plan(conflict_evidence(complete=True))

    handoff = HANDOFF.assess_handoff(branch, conflict_report)
    assert sync_report["status"] == "incomplete"
    assert branch["status"] == "blocked"
    assert branch["operation"] == "none"
    assert handoff["status"] == "blocked"
    assert handoff["execution"] == "none"


def test_mismatched_revision_evidence_is_blocked():
    sync_report = SYNC.build_plan(sync_snapshot())
    branch = sync_report["plans"][0]
    conflict_report = CONFLICT.build_plan(
        conflict_evidence(base_sha="d" * 40, head_sha=branch["expected_head_sha"])
    )

    handoff = HANDOFF.assess_handoff(branch, conflict_report)
    assert handoff["status"] == "blocked"
    assert any("base_sha does not match" in reason for reason in handoff["reasons"])
    assert handoff["execution"] == "none"
    assert handoff["resolution_applied"] is False


def test_incomplete_or_empty_conflict_inventory_cannot_become_review_ready():
    branch = SYNC.build_plan(sync_snapshot())["plans"][0]
    incomplete = CONFLICT.build_plan(conflict_evidence(complete=False))
    empty = CONFLICT.build_plan({**conflict_evidence(), "conflicts": []})

    assert HANDOFF.assess_handoff(branch, incomplete)["status"] == "blocked"
    assert HANDOFF.assess_handoff(branch, empty)["status"] == "blocked"


def test_handoff_rejects_non_conflict_sync_plan_and_malformed_inputs():
    current = SYNC.build_plan(sync_snapshot())["plans"][0]
    conflict_report = CONFLICT.build_plan(conflict_evidence())
    non_conflict = {**current, "status": "planned", "operation": "refresh_pr_branch"}

    assert HANDOFF.assess_handoff(non_conflict, conflict_report)["status"] == "blocked"
    assert HANDOFF.assess_handoff(None, conflict_report)["status"] == "blocked"
    assert HANDOFF.assess_handoff(current, None)["status"] == "blocked"
