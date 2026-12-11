"""Tests for the read-only shared-overlay GitHub PR auditor."""
import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("shared_overlay_github_audit", ROOT / "scripts" / "shared_overlay_github_audit.py")
A = importlib.util.module_from_spec(SPEC)
assert SPEC and SPEC.loader
SPEC.loader.exec_module(A)

SHA = "a" * 40


def pr(state="open", sha=SHA):
    return {"state": state, "draft": True, "head": {"sha": sha}, "base": {"ref": "main", "sha": "b" * 40}}


def test_success_is_review_required_and_bound_to_head():
    result = A.build_audit("owner/repo", 12, pr(),
        {"check_runs": [{"name": "unit", "status": "completed", "conclusion": "success", "head_sha": SHA}]},
        {"statuses": [{"context": "legacy", "state": "success"}]}, "2026-12-10T00:00:00Z")
    assert result["outcome"] == "success_review_required"
    assert result["head_sha"] == SHA
    assert result["merge_performed"] is False
    assert len(result["record_sha256"]) == 64


def test_pending_and_failed_checks_are_not_success():
    pending = A.build_audit("owner/repo", 12, pr(),
        {"check_runs": [{"name": "unit", "status": "in_progress", "conclusion": None, "head_sha": SHA}]},
        {"statuses": []}, "now")
    assert pending["outcome"] == "pending"
    failed = A.build_audit("owner/repo", 12, pr(),
        {"check_runs": [{"name": "unit", "status": "completed", "conclusion": "failure", "head_sha": SHA}]},
        {"statuses": []}, "now")
    assert failed["outcome"] == "failed"


def test_skips_require_human_review_and_stale_evidence_blocks():
    skipped = A.build_audit("owner/repo", 12, pr(),
        {"check_runs": [{"name": "optional", "status": "completed", "conclusion": "skipped", "head_sha": SHA}]},
        {"statuses": []}, "now")
    assert skipped["outcome"] == "complete_with_skips_review_required"
    stale = A.build_audit("owner/repo", 12, pr(),
        {"check_runs": [{"name": "unit", "status": "completed", "conclusion": "success", "head_sha": "c" * 40}]},
        {"statuses": []}, "now")
    assert stale["outcome"] == "blocked_stale_check_evidence"


def test_missing_check_run_head_sha_is_unbound_and_blocks():
    unbound = A.build_audit("owner/repo", 12, pr(),
        {"check_runs": [{"name": "unit", "status": "completed", "conclusion": "success"}]},
        {"statuses": []}, "now")
    assert unbound["outcome"] == "blocked_stale_check_evidence"


def test_closed_pr_and_missing_evidence_block():
    closed = A.build_audit("owner/repo", 12, pr(state="closed"),
        {"check_runs": [{"name": "unit", "status": "completed", "conclusion": "success", "head_sha": SHA}]},
        {"statuses": []}, "now")
    assert closed["outcome"] == "blocked_pr_not_open"
    missing = A.build_audit("owner/repo", 12, pr(), {"check_runs": []}, {"statuses": []}, "now")
    assert missing["outcome"] == "blocked_no_check_evidence"


def test_api_audit_reads_exact_pr_head_only():
    class FakeAPI:
        def __init__(self):
            self.paths = []
        def get(self, path):
            self.paths.append(path)
            if path.endswith("/pulls/12"):
                return pr()
            if path.endswith("/check-runs"):
                return {"check_runs": [{"name": "unit", "status": "completed", "conclusion": "success", "head_sha": SHA}]}
            if path.endswith("/status"):
                return {"statuses": []}
            raise AssertionError(path)
    api = FakeAPI()
    result = A.audit("owner/repo", 12, api, "now")
    assert result["outcome"] == "success_review_required"
    assert all(SHA in path for path in api.paths[1:])
