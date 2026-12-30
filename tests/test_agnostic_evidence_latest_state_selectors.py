import importlib.util
from pathlib import Path

SPEC = importlib.util.spec_from_file_location(
    "agnostic_evidence_latest_state",
    Path(__file__).resolve().parents[1] / "scripts/agnostic_evidence_latest_state.py",
)
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)

SHA_A = "a" * 40
SHA_B = "b" * 40
SHA_C = "c" * 40


def test_latest_commit_selects_unique_ancestry_descendant():
    rows = [
        {"sha": SHA_A, "parent_shas": [], "ancestor_shas": []},
        {"sha": SHA_B, "parent_shas": [SHA_A], "ancestor_shas": [SHA_A]},
    ]
    result = MODULE.select_latest_commit(rows, complete_history=True)
    assert result["status"] == "selected"
    assert result["selected"]["sha"] == SHA_B
    assert result["execution_enabled"] is False


def test_latest_commit_fails_closed_for_incomplete_or_divergent_history():
    row = [{"sha": SHA_A, "parent_shas": []}]
    assert MODULE.select_latest_commit(row, complete_history=False)["status"] == "incomplete"
    divergent = [
        {"sha": SHA_A, "parent_shas": [], "ancestor_shas": []},
        {"sha": SHA_B, "parent_shas": [], "ancestor_shas": []},
    ]
    assert MODULE.select_latest_commit(divergent, complete_history=True)["status"] == "ambiguous"


def test_latest_head_requires_exact_ref_and_consistent_full_sha():
    rows = [
        {"ref": "refs/heads/main", "sha": SHA_A},
        {"ref": "refs/heads/release", "sha": SHA_B},
    ]
    assert MODULE.select_latest_head(rows, exact_ref="refs/heads/main")["selected"]["sha"] == SHA_A
    conflict = rows + [{"ref": "refs/heads/main", "sha": SHA_C}]
    assert MODULE.select_latest_head(conflict, exact_ref="refs/heads/main")["status"] == "ambiguous"
    assert MODULE.select_latest_head(rows, exact_ref="refs/heads/main", complete=False)["status"] == "incomplete"


def test_latest_merge_ignores_candidates_and_requires_completed_event_identity():
    rows = [
        {"state": "open", "mergeable": True},
        {"state": "merged", "event_id": "m1", "merged_at": "2026-12-25T10:00:00Z",
         "source_change_id": "PR-1", "target_ref": "refs/heads/main"},
        {"state": "queued", "event_id": "m2"},
    ]
    result = MODULE.select_latest_merge(rows, complete=True)
    assert result["status"] == "selected"
    assert result["selected"]["event_id"] == "m1"
    assert MODULE.select_latest_merge(rows, complete=False)["status"] == "incomplete"


def test_latest_merge_ties_are_ambiguous_and_missing_event_identity_incomplete():
    timestamp = "2026-12-25T10:00:00Z"
    base = {"state": "merged", "merged_at": timestamp, "source_change_id": "PR-1", "target_ref": "main"}
    assert MODULE.select_latest_merge(
        [dict(base, event_id="m1"), dict(base, event_id="m2")], complete=True
    )["status"] == "ambiguous"
    assert MODULE.select_latest_merge([dict(base, event_id=None)], complete=True)["status"] == "incomplete"


def test_treatment_requires_evidence_and_never_executes():
    no_evidence = MODULE.recommend_treatment({"finding_id": "f1", "confidence": "confirmed", "evidence": []})
    assert no_evidence["disposition"] == "gather_evidence"
    confirmed = MODULE.recommend_treatment({
        "finding_id": "f2", "confidence": "confirmed", "evidence_complete": True,
        "evidence": [{"evidence_id": "ev1"}],
    })
    assert confirmed["disposition"] == "propose_remediation"
    assert confirmed["approval_required"] is True
    assert confirmed["execution_enabled"] is False
    probable = MODULE.recommend_treatment({
        "finding_id": "f3", "confidence": "probable", "evidence_complete": True,
        "evidence": [{"evidence_id": "ev2"}],
    })
    assert probable["disposition"] == "human_decision"


def test_latest_commit_uses_complete_ancestor_evidence_for_intermediate_history():
    rows = [
        {"sha": SHA_A, "parent_shas": []},
        {"sha": SHA_B, "parent_shas": [SHA_C], "ancestor_shas": [SHA_A, SHA_C]},
    ]
    assert MODULE.select_latest_commit(rows, complete_history=True)["selected"]["sha"] == SHA_B


def test_latest_merge_rejects_timezone_naive_completion_timestamp():
    row = {"state": "merged", "event_id": "m1", "merged_at": "2026-12-25T10:00:00",
           "source_change_id": "PR-1", "target_ref": "refs/heads/main"}
    assert MODULE.select_latest_merge([row], complete=True)["status"] == "incomplete"
