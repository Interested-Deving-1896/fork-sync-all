from __future__ import annotations
import importlib.util
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("agnostic_safe_rebase", ROOT / "scripts" / "agnostic_safe_rebase.py")
MODULE = importlib.util.module_from_spec(SPEC)
assert SPEC and SPEC.loader
sys.modules[SPEC.name] = MODULE
SPEC.loader.exec_module(MODULE)

def pr(number=1, **overrides):
    value = {
        "number": number, "state": "open", "draft": False,
        "base_repo": "owner/repo", "base_ref": "main", "base_sha": "base-1",
        "head_repo": "owner/repo", "head_ref": f"feature-{number}", "head_sha": f"head-{number}",
        "base_ahead_by": 2, "head_ahead_by": 0, "comparison_consistent": True,
        "merge_base_sha": "merge-1", "base_ref_exists": True, "head_ref_exists": True,
        "protected": False, "shared_branch": False, "branch_consumers": [],
        "signed_commits": False, "required_checks_state": "success", "review_state": "approved",
        "provider_rebase_supported": True, "descendant_prs": [], "mergeable_state": "behind"
    }
    value.update(overrides)
    return value

def snapshot(*prs, **overrides):
    value = {"schema_version": 1, "snapshot_id": "s1", "observed_at": "2026-12-25T00:00:00Z",
             "policy_revision": "v1", "repository": "owner/repo", "incomplete_reasons": [],
             "pull_requests": list(prs)}
    value.update(overrides)
    return value

def test_eligible_candidate_is_review_only_and_lease_guarded():
    report = MODULE.build_plan(snapshot(pr()))
    item = report["plans"][0]
    assert item["status"] == "planned_review"
    assert item["operation"] == "rebase_head_onto_base"
    assert item["expected_head_sha"] == "head-1"
    assert item["expected_base_sha"] == "base-1"
    assert item["lease_required"] and item["requires_authorization"]
    assert report["read_only"] and report["provider_writes"] is False
    assert report["execution"] == "none"

def test_identical_and_head_ahead_are_noops():
    report = MODULE.build_plan(snapshot(pr(1, base_ahead_by=0, head_ahead_by=0),
                                         pr(2, base_ahead_by=0, head_ahead_by=2)))
    assert all(p["status"] == "already_current" and p["operation"] == "none" for p in report["plans"])

def test_diverged_history_never_gets_rebase_operation():
    item = MODULE.build_plan(snapshot(pr(base_ahead_by=2, head_ahead_by=1)))["plans"][0]
    assert item["status"] == "conflict_review" and item["operation"] == "none"

def test_incomplete_snapshot_blocks_candidate():
    item = MODULE.build_plan(snapshot(pr(), incomplete_reasons=["page unavailable"]))["plans"][0]
    assert item["status"] == "blocked" and item["operation"] == "none"

def test_signed_shared_protected_and_stacked_heads_are_blocked():
    cases = [pr(signed_commits=True), pr(shared_branch=True), pr(protected=True),
             pr(descendant_prs=[22]), pr(branch_consumers=None)]
    for candidate in cases:
        item = MODULE.build_plan(snapshot(candidate))["plans"][0]
        assert item["status"] == "blocked" and item["operation"] == "none"

def test_checks_review_and_provider_capability_must_be_verified():
    cases = [pr(required_checks_state="pending"), pr(review_state="unknown"),
             pr(provider_rebase_supported=False)]
    for candidate in cases:
        item = MODULE.build_plan(snapshot(candidate))["plans"][0]
        assert item["status"] == "blocked" and item["operation"] == "none"

def test_fork_head_and_missing_refs_are_blocked():
    cases = [pr(head_repo="fork/repo"), pr(head_ref_exists=False)]
    for candidate in cases:
        item = MODULE.build_plan(snapshot(candidate))["plans"][0]
        assert item["status"] == "blocked" and item["operation"] == "none"

def test_duplicate_numbers_and_missing_shas_are_rejected():
    try:
        MODULE.build_plan(snapshot(pr(1), pr(1, head_ref="other")))
    except MODULE.SnapshotError:
        pass
    else:
        raise AssertionError("duplicate PR numbers must fail")
    broken = pr()
    broken.pop("head_sha")
    try:
        MODULE.build_plan(snapshot(broken))
    except MODULE.SnapshotError:
        pass
    else:
        raise AssertionError("missing exact SHA must fail")

def test_plan_digest_is_deterministic():
    a = MODULE.build_plan(snapshot(pr()))
    b = MODULE.build_plan(snapshot(pr()))
    assert a["plan_digest"] == b["plan_digest"]
