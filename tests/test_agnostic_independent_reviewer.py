import importlib.util
from pathlib import Path


MODULE_PATH = Path(__file__).resolve().parents[1] / "scripts" / "agnostic_independent_reviewer.py"
SPEC = importlib.util.spec_from_file_location("agnostic_independent_reviewer", MODULE_PATH)
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


def base_snapshot():
    return {
        "repository": "owner/repo", "pull_request": 7,
        "author_login": "Interested-Deving-1896", "head_sha": "abc123",
        "reviewer_candidates": [
            {"login": "Interested-Deving-1896", "eligible": True, "permission_verified": True},
            {"login": "reviewer-one", "eligible": True, "permission_verified": True},
            {"login": "reviewer-two", "eligible": True, "permission_verified": False},
        ],
        "reviews": [],
        "evidence": [
            {"type": "ci", "producer": "GitHub Actions", "head_sha": "abc123"},
            {"type": "vouch", "producer": "Vouch", "head_sha": "oldsha"},
        ],
    }


def test_designated_founder_author_is_exempt_without_fabricating_approval():
    result = MODULE.evaluate(base_snapshot())
    assert result["independent_review_exempt"] is True
    assert result["review_required"] is False
    assert result["review_exemption_reason"]
    assert result["status"] == "author_exempt_review_not_required"
    assert result["independent_approvals"] == []
    assert result["merge_permitted"] is False


def test_founder_exemption_does_not_bypass_other_high_risk_gates():
    snapshot = base_snapshot()
    snapshot["risk_classes"] = ["workflow_privilege", "credential"]
    result = MODULE.evaluate(snapshot)
    assert result["independent_review_exempt"] is True
    assert result["review_required"] is False
    assert result["status"] == "author_exempt_but_other_gates_blocked"
    assert result["other_gates_clear"] is False
    assert result["blocked_risk_classes"] == ["credential", "workflow_privilege"]
    assert result["merge_permitted"] is False


def test_non_exempt_contributor_still_requires_review():
    snapshot = base_snapshot()
    snapshot["author_login"] = "another-contributor"
    result = MODULE.evaluate(snapshot)
    assert result["independent_review_exempt"] is False
    assert result["review_required"] is True
    assert result["preferred_reviewer"] == "Interested-Deving-1896"
    assert result["status"] == "review_required"


def test_author_and_unverified_or_conflicted_candidates_are_rejected():
    snapshot = base_snapshot()
    snapshot["reviewer_candidates"].append(
        {"login": "reviewer-three", "eligible": True, "permission_verified": True, "conflicted": True}
    )
    result = MODULE.evaluate(snapshot)
    rejected = {item["login"]: item["reason"] for item in result["rejected_reviewers"]}
    assert rejected["Interested-Deving-1896"] == "author_conflict"
    assert rejected["reviewer-two"] == "permission_unverified"
    assert rejected["reviewer-three"] == "declared_conflict"


def test_only_exact_head_independent_human_approval_counts():
    snapshot = base_snapshot()
    snapshot["author_login"] = "another-contributor"
    snapshot["reviews"] = [
        {"reviewer_login": "another-contributor", "state": "APPROVED", "permission_verified": True, "commit_id": "abc123"},
        {"reviewer_login": "reviewer-one", "state": "APPROVED", "permission_verified": True, "commit_id": "oldsha"},
        {"reviewer_login": "reviewer-two", "state": "APPROVED", "permission_verified": False, "commit_id": "abc123"},
        {"reviewer_login": "reviewer-one", "state": "APPROVED", "permission_verified": True, "commit_id": "abc123"},
    ]
    result = MODULE.evaluate(snapshot)
    assert result["independent_approvals"] == ["reviewer-one"]
    assert result["status"] == "independent_approval_observed"


def test_automated_and_vouch_evidence_never_counts_as_approval_and_stale_is_separated():
    result = MODULE.evaluate(base_snapshot())
    assert result["automated_evidence_is_human_approval"] is False
    assert result["vouch_is_approval"] is False
    assert [item["type"] for item in result["current_evidence"]] == ["ci"]
    assert [item["type"] for item in result["stale_evidence"]] == ["vouch"]
    assert result["independent_approvals"] == []


def test_self_attestation_is_distinct_and_high_risk_remains_blocked_for_others():
    snapshot = base_snapshot()
    snapshot["author_login"] = "another-contributor"
    snapshot["reviewer_candidates"] = []
    snapshot["self_attestation"] = {
        "record_type": "sole_contributor_attestation", "author_login": "another-contributor",
        "head_sha": "abc123", "reason_no_reviewer": "No other eligible contributor is available.",
        "self_authored": True,
    }
    result = MODULE.evaluate(snapshot)
    assert result["status"] == "sole_contributor_attestation_only"
    assert result["sole_contributor_attestation_valid"] is True
    snapshot["risk_classes"] = ["workflow_privilege"]
    result = MODULE.evaluate(snapshot)
    assert result["status"] == "blocked_no_eligible_independent_reviewer"
    assert result["blocked_risk_classes"] == ["workflow_privilege"]


def test_every_decision_is_report_only_and_never_authorizes_merge_or_writes():
    result = MODULE.evaluate(base_snapshot())
    assert result["mode"] == "report_only"
    assert result["merge_permitted"] is False
    assert result["provider_writes_performed"] is False


def test_attestation_does_not_replace_an_available_independent_reviewer_for_others():
    snapshot = base_snapshot()
    snapshot["author_login"] = "another-contributor"
    snapshot["self_attestation"] = {
        "record_type": "sole_contributor_attestation", "author_login": "another-contributor",
        "head_sha": "abc123", "reason_no_reviewer": "No other eligible contributor is available.",
        "self_authored": True,
    }
    result = MODULE.evaluate(snapshot)
    assert result["preferred_reviewer"] == "Interested-Deving-1896"
    assert result["status"] == "review_required"
