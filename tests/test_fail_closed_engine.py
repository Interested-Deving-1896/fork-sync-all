"""Fail-closed decision contract tests."""
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from fail_closed_engine import evaluate_transition  # noqa: E402

NOW = datetime(2026, 1, 1, tzinfo=timezone.utc)
POLICY = {"policy_id": "test-v1", "authorized": True, "required_evidence": ["checks", "review"], "max_evidence_age_seconds": 3600}


def evidence():
    stamp = "2025-12-31T23:00:00Z"
    return {key: {"status": "satisfied", "observed_at": stamp} for key in ("checks", "review")}


def test_all_fresh_evidence_and_explicit_authorization_allow():
    assert evaluate_transition(POLICY, evidence(), now=NOW)["decision"] == "allow"


def test_missing_evidence_is_indeterminate():
    result = evaluate_transition(POLICY, {"checks": evidence()["checks"]}, now=NOW)
    assert result["decision"] == "indeterminate"
    assert any(item["code"] == "evidence_missing" for item in result["reasons"])


def test_explicit_denial_wins_over_complete_evidence():
    policy = {**POLICY, "authorized": False}
    assert evaluate_transition(policy, evidence(), now=NOW)["decision"] == "deny"


def test_stale_or_malformed_evidence_never_allows():
    items = evidence()
    items["checks"]["expires_at"] = "2025-12-31T23:30:00Z"
    assert evaluate_transition(POLICY, items, now=NOW)["decision"] == "indeterminate"


def test_failed_evidence_denies():
    items = evidence()
    items["review"]["status"] = "failed"
    assert evaluate_transition(POLICY, items, now=NOW)["decision"] == "deny"


def test_naive_clock_is_not_trusted():
    assert evaluate_transition(POLICY, evidence(), now=datetime(2026, 1, 1))["decision"] == "indeterminate"


def test_evidence_older_than_policy_window_is_stale():
    items = evidence()
    items["checks"]["observed_at"] = "2025-12-31T22:59:59Z"
    result = evaluate_transition(POLICY, items, now=NOW)
    assert result["decision"] == "indeterminate"
    assert any(item["code"] == "evidence_stale" for item in result["reasons"])


def test_policy_without_freshness_window_is_indeterminate():
    policy = {key: value for key, value in POLICY.items() if key != "max_evidence_age_seconds"}
    assert evaluate_transition(policy, evidence(), now=NOW)["decision"] == "indeterminate"
