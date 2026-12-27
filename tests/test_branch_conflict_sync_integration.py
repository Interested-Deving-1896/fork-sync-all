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
            "base_ref": "main",
            "base_sha": "a" * 40,
            "head_repo": "owner/repo",
            "head_ref": "feature",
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


def test_diverged_sync_plan_hands_off_only_to_separate_conflict_evidence():
    sync_report = SYNC.build_plan(sync_snapshot())
    branch = sync_report["plans"][0]

    assert branch["relationship"] == "diverged"
    assert branch["status"] == "conflict_review"
    assert branch["operation"] == "manual_review"
    assert branch["expected_base_sha"] == "a" * 40
    assert branch["expected_head_sha"] == "b" * 40
    assert sync_report["execution"] == "none"
    assert sync_report["force_push"] is False
    assert sync_report["pr_merge"] is False

    # Conflict details are not inferred from ancestry counts. They must arrive
    # as a separate, revision-matched evidence inventory.
    evidence = conflict_evidence(
        base_sha=branch["expected_base_sha"],
        head_sha=branch["expected_head_sha"],
    )
    conflict_report = CONFLICT.build_plan(evidence)
    item = conflict_report["conflicts"][0]

    assert conflict_report["status"] == "review_required"
    assert item["disposition"] == "manual_resolution_candidate"
    assert conflict_report["read_only"] is True
    assert conflict_report["resolution_applied"] is False
    assert conflict_report["branch_update"] is False
    assert conflict_report["execution"] == "none"


def test_incomplete_sync_inventory_cannot_be_overridden_by_clean_conflict_report():
    sync_report = SYNC.build_plan(sync_snapshot(incomplete_reasons=["comparison page unavailable"]))
    branch = sync_report["plans"][0]
    conflict_report = CONFLICT.build_plan(conflict_evidence(complete=True))

    assert sync_report["status"] == "incomplete"
    assert branch["status"] == "blocked"
    assert branch["operation"] == "none"
    # A downstream no-conflict/complete report cannot authorize an upstream
    # branch plan. The two reports remain independently qualified.
    assert conflict_report["status"] == "review_required"
    assert sync_report["execution"] == "none"
    assert conflict_report["execution"] == "none"


def test_mismatched_revision_evidence_is_not_accepted_as_same_handoff():
    sync_report = SYNC.build_plan(sync_snapshot())
    branch = sync_report["plans"][0]
    evidence = conflict_evidence(base_sha="d" * 40, head_sha=branch["expected_head_sha"])

    conflict_report = CONFLICT.build_plan(evidence)
    assert evidence["base_sha"] != branch["expected_base_sha"]
    assert conflict_report["base_sha"] != branch["expected_base_sha"]
    # The handoff contract requires the caller to reject this mismatch; neither
    # component silently rewrites or normalizes revision identities.
    assert conflict_report["execution"] == "none"
    assert conflict_report["resolution_applied"] is False
