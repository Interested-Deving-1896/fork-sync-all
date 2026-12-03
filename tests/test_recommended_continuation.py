"""Tests for FSA's read-only Recommended Continuation Engine."""
import importlib.util
from pathlib import Path

MODULE = Path(__file__).resolve().parents[1] / "scripts" / "recommended_continuation.py"
spec = importlib.util.spec_from_file_location("recommended_continuation", MODULE)
rc = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rc)


def test_candidate_next_step_is_ranked_deterministically():
    data = {"candidate_actions": [
        {"id": "b", "state": "ready", "evidence_state": "verified", "priority": 20},
        {"id": "a", "state": "ready", "evidence_state": "verified", "priority": 10},
    ]}
    report = rc.recommend(data)
    assert [x["id"] for x in report["recommendations"]] == ["a", "b"]
    assert report["recommendations"][0]["category"] == "candidate_next_step"


def test_missing_evidence_is_evidence_first():
    data = {"candidate_actions": [{"id": "a", "state": "ready", "evidence_state": "partial"}]}
    assert rc.recommend(data)["recommendations"][0]["category"] == "evidence_first"


def test_protected_action_never_self_authorizes():
    for claimed_authorization in ("authorized", "approved", None):
        data = {"candidate_actions": [{
            "id": "a", "state": "ready", "evidence_state": "verified",
            "protected": True, "authorization": claimed_authorization
        }]}
        item = rc.recommend(data)["recommendations"][0]
        assert item["category"] == "human_authorization_required"
        assert item["authorization_decision"] == "not_evaluated"


def test_blockers_precede_readiness():
    data = {"candidate_actions": [
        {"id": "a", "state": "ready", "evidence_state": "verified", "blockers": ["b"]}
    ]}
    assert rc.recommend(data)["recommendations"][0]["category"] == "blocked"


def test_prerequisites_are_not_assumed_satisfied():
    data = {"candidate_actions": [{
        "id": "a", "state": "ready", "evidence_state": "verified",
        "prerequisites": [{"id": "p", "status": "satisfied"}]
    }]}
    item = rc.recommend(data)["recommendations"][0]
    assert item["category"] == "blocked"
    assert "cannot verify" in item["reason"]


def test_engine_never_schedules_or_dispatches():
    report = rc.recommend({"candidate_actions": []})
    assert report["execution_performed"] is False
    assert report["scheduler_invoked"] is False
    assert report["dispatcher_invoked"] is False
