"""Fail-closed tests for the offline ARTM evaluator."""
import importlib.util
from datetime import datetime, timezone
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "agnostic-ready-to-merge.py"
SPEC = importlib.util.spec_from_file_location("agnostic_ready_to_merge", SCRIPT)
ENGINE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(ENGINE)

NOW = datetime(2026, 12, 23, 12, 0, tzinfo=timezone.utc)


def candidate():
    return {
        "candidate_id": "gh:org/repo#42",
        "provider": "github",
        "resource_id": "org/repo#42",
        "url": "https://github.com/org/repo/pull/42",
        "title": "Example change",
        "state": "open",
        "draft": False,
        "head_sha": "a" * 40,
        "base_branch": "main",
        "base_sha": "b" * 40,
        "verdict": "ready",
        "assessed_at": "2026-12-23T11:59:00Z",
        "expires_at": "2026-12-23T13:00:00Z",
        "gates": [{"gate_id": "ci", "result": "pass",
                   "reason_codes": [], "evidence_ids": ["ci-run"]}],
        "evidence": [{
            "evidence_id": "ci-run", "source": "official-checks-api",
            "source_class": "required_check", "claim": "required checks passed",
            "observed_at": "2026-12-23T11:59:00Z", "freshness_seconds": 3600,
            "result": "supports", "source_sha": "a" * 40,
        }],
    }


def register(item=None):
    return {"target_branch_policy": {"default_target": "main", "allowed_targets": ["main"]},
            "candidates": [item or candidate()]}


def verdict(item=None, max_age=3600):
    return ENGINE.evaluate_register(register(item), NOW, max_age)["candidates"][0]


def test_ready_requires_fresh_exact_head_evidence():
    assert verdict()["verdict"] == "ready"


def test_draft_is_excluded_even_if_claimed_ready():
    item = candidate()
    item["draft"] = True
    assert verdict(item)["verdict"] == "excluded"


def test_non_open_is_excluded():
    item = candidate()
    item["state"] = "closed"
    assert verdict(item)["verdict"] == "excluded"


def test_non_main_target_is_excluded_by_default_policy():
    item = candidate()
    item["base_branch"] = "develop"
    assert verdict(item)["verdict"] == "excluded"


def test_failed_gate_is_not_ready():
    item = candidate()
    item["gates"][0]["result"] = "fail"
    assert verdict(item)["verdict"] == "not_ready"


def test_pending_gate_waits():
    item = candidate()
    item["gates"][0]["result"] = "pending"
    assert verdict(item)["verdict"] == "waiting"


def test_unknown_gate_fails_closed():
    item = candidate()
    item["gates"][0]["result"] = "unknown"
    assert verdict(item)["verdict"] == "needs_attention"


def test_missing_gate_evidence_fails_closed():
    item = candidate()
    item["gates"][0]["evidence_ids"] = []
    assert verdict(item)["verdict"] == "needs_attention"


def test_missing_evidence_reference_fails_closed():
    item = candidate()
    item["gates"][0]["evidence_ids"] = ["missing"]
    assert verdict(item)["verdict"] == "needs_attention"


def test_stale_evidence_fails_closed():
    item = candidate()
    item["evidence"][0]["observed_at"] = "2026-12-23T10:00:00Z"
    assert verdict(item)["verdict"] == "needs_attention"


def test_future_evidence_fails_closed():
    item = candidate()
    item["evidence"][0]["observed_at"] = "2026-12-23T12:01:00Z"
    assert verdict(item)["verdict"] == "needs_attention"


def test_head_sha_mismatch_fails_closed():
    item = candidate()
    item["evidence"][0]["source_sha"] = "c" * 40
    assert verdict(item)["verdict"] == "needs_attention"


def test_non_supporting_evidence_fails_closed():
    item = candidate()
    item["evidence"][0]["result"] = "neutral"
    assert verdict(item)["verdict"] == "needs_attention"


def test_no_gates_fails_closed():
    item = candidate()
    item["gates"] = []
    assert verdict(item)["verdict"] == "needs_attention"


def test_report_never_authorizes_merge():
    report = ENGINE.evaluate_register(register(), NOW)
    assert report["merge_authorized"] is False
    assert report["execution_enabled"] is False


def test_report_counts_verdicts():
    item = candidate()
    item["gates"][0]["result"] = "fail"
    report = ENGINE.evaluate_register(register(item), NOW)
    assert report["counts"]["not_ready"] == 1
    assert report["candidate_count"] == 1
