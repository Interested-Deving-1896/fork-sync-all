from __future__ import annotations

import importlib.util
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("branch_sync_engine", ROOT / "scripts" / "branch_sync_engine.py")
MODULE = importlib.util.module_from_spec(SPEC)
assert SPEC and SPEC.loader
sys.modules[SPEC.name] = MODULE
SPEC.loader.exec_module(MODULE)


def pr(number=1, **overrides):
    value = {
        "number": number,
        "state": "open",
        "draft": False,
        "base_repo": "owner/repo",
        "base_ref": "main",
        "base_sha": "base-sha",
        "head_repo": "owner/repo",
        "head_ref": f"feature-{number}",
        "head_sha": f"head-sha-{number}",
        "base_ahead_by": 3,
        "head_ahead_by": 0,
        "comparison_consistent": True,
        "base_ref_exists": True,
        "head_ref_exists": True,
        "mergeable_state": "clean",
        "protected": False,
    }
    value.update(overrides)
    return value


def snapshot(*prs, **overrides):
    value = {
        "schema_version": 1,
        "repository": "owner/repo",
        "snapshot_id": "snapshot-1",
        "observed_at": "2026-12-04T00:00:00Z",
        "pull_requests": list(prs),
        "incomplete_reasons": [],
    }
    value.update(overrides)
    return value


def test_behind_pr_gets_merge_update_plan_with_exact_sha_guards():
    report = MODULE.build_plan(snapshot(pr()))
    item = report["plans"][0]
    assert item["status"] == "planned"
    assert item["operation"] == "refresh_pr_branch"
    assert item["strategy"] == "merge_update_only"
    assert item["expected_head_sha"] == "head-sha-1"
    assert item["expected_base_sha"] == "base-sha"
    assert report["read_only"] is True
    assert report["execution"] == "none"
    assert report["force_push"] is False
    assert report["pr_merge"] is False


def test_identical_and_head_ahead_branches_are_not_refreshed():
    identical = pr(1, base_ahead_by=0, head_ahead_by=0)
    head_ahead = pr(2, base_ahead_by=0, head_ahead_by=2)
    report = MODULE.build_plan(snapshot(identical, head_ahead))
    assert [p["status"] for p in report["plans"]] == ["already_current", "already_current"]
    assert all(p["operation"] == "none" for p in report["plans"])


def test_diverged_branch_requires_manual_review_and_never_force_pushes():
    report = MODULE.build_plan(snapshot(pr(base_ahead_by=2, head_ahead_by=1)))
    item = report["plans"][0]
    assert item["status"] == "conflict_review"
    assert item["operation"] == "manual_review"
    assert report["force_push"] is False


def test_incomplete_inventory_blocks_every_write_plan():
    report = MODULE.build_plan(snapshot(pr(), incomplete_reasons=["page 2 unavailable"]))
    assert report["status"] == "incomplete"
    assert report["plans"][0]["status"] == "blocked"
    assert report["plans"][0]["operation"] == "none"


def test_unknown_or_inconsistent_comparison_fails_closed():
    report = MODULE.build_plan(snapshot(pr(comparison_consistent=False)))
    assert report["plans"][0]["status"] == "blocked"
    assert report["plans"][0]["operation"] == "none"


def test_fork_owned_head_is_not_eligible_for_automatic_refresh():
    report = MODULE.build_plan(snapshot(pr(head_repo="contributor/repo")))
    assert report["plans"][0]["status"] == "blocked"
    assert "fork-owned head branch" in " ".join(report["plans"][0]["reasons"])


def test_missing_ref_or_unresolved_mergeability_blocks_refresh():
    missing = pr(head_ref_exists=False)
    unknown_mergeability = pr(2, mergeable_state="unknown")
    report = MODULE.build_plan(snapshot(missing, unknown_mergeability))
    assert all(p["status"] == "blocked" for p in report["plans"])
    assert all(p["operation"] == "none" for p in report["plans"])


def test_stacked_prs_are_ordered_parent_first_and_stale_parent_blocks_child():
    parent = pr(10, head_ref="parent", base_ref="main", base_sha="main-sha", head_sha="parent-sha")
    child = pr(11, head_ref="child", base_ref="parent", base_sha="old-parent-sha", head_sha="child-sha")
    report = MODULE.build_plan(snapshot(child, parent))
    assert report["parent_first_order"] == [10, 11]
    assert report["plans"][0]["pr"] == 10
    child_plan = next(p for p in report["plans"] if p["pr"] == 11)
    assert child_plan["status"] == "blocked"
    assert "branch topology evidence is ambiguous or stale" in " ".join(child_plan["reasons"])


def test_stack_parent_sha_must_match_exact_parent_head():
    parent = pr(10, head_ref="parent", base_sha="main-sha", head_sha="parent-sha")
    child = pr(11, base_ref="parent", base_sha="stale-parent-sha")
    report = MODULE.build_plan(snapshot(parent, child))
    assert any(f["code"] == "stale_stack_parent" for f in report["findings"])
    assert next(p for p in report["plans"] if p["pr"] == 11)["status"] == "blocked"


def test_ambiguous_parent_and_duplicate_pr_numbers_are_rejected_or_blocked():
    p1 = pr(10, head_ref="shared")
    p2 = pr(12, head_ref="shared")
    child = pr(11, base_ref="shared")
    report = MODULE.build_plan(snapshot(p1, p2, child))
    assert any(f["code"] == "ambiguous_stack_parent" for f in report["findings"])
    try:
        MODULE.build_plan(snapshot(pr(1), pr(1, head_ref="other")))
    except MODULE.SnapshotError:
        pass
    else:
        raise AssertionError("duplicate PR numbers must be rejected")


def test_markdown_report_is_deterministic_and_states_read_only_boundary():
    report = MODULE.build_plan(snapshot(pr()))
    first = MODULE.render_markdown(report)
    second = MODULE.render_markdown(report)
    assert first == second
    assert "read-only" in first
    assert "does not update branches" in first



def test_unknown_protection_state_blocks_refresh():
    report = MODULE.build_plan(snapshot(pr(protected=None)))
    item = report["plans"][0]
    assert item["status"] == "blocked"
    assert "protection state is not verified" in " ".join(item["reasons"])


def test_unrecognized_mergeability_state_blocks_refresh():
    report = MODULE.build_plan(snapshot(pr(mergeable_state="has_hooks")))
    item = report["plans"][0]
    assert item["status"] == "blocked"
    assert item["operation"] == "none"



def test_missing_open_or_draft_state_evidence_blocks_refresh():
    missing_state = pr()
    missing_state.pop("state")
    missing_draft = pr(2)
    missing_draft.pop("draft")
    report = MODULE.build_plan(snapshot(missing_state, missing_draft))
    assert all(p["status"] == "blocked" for p in report["plans"])
    assert all(p["operation"] == "none" for p in report["plans"])
