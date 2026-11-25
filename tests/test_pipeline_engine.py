"""Pipeline planner contract tests; planning never executes."""
import sys
from pathlib import Path
from datetime import datetime, timezone

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from pipeline_engine import plan_pipeline  # noqa: E402


def test_plans_deterministic_dependency_order():
    result = plan_pipeline({"stages": [
        {"id": "publish", "depends_on": ["build"]},
        {"id": "build", "depends_on": []},
        {"id": "audit", "depends_on": []},
    ]})
    assert result["status"] == "planned"
    assert result["order"] == ["audit", "build", "publish"]
    assert result["execution"] == "none_plan_only"


def test_unknown_dependency_blocks_plan():
    result = plan_pipeline({"stages": [{"id": "deploy", "depends_on": ["missing"]}]})
    assert result["status"] == "blocked"
    assert result["order"] == []


def test_cycle_blocks_plan():
    result = plan_pipeline({"stages": [
        {"id": "a", "depends_on": ["b"]},
        {"id": "b", "depends_on": ["a"]},
    ]})
    assert result["status"] == "blocked"
    assert any(item["code"] == "dependency_cycle" for item in result["findings"])


def test_duplicate_ids_block_plan():
    result = plan_pipeline({"stages": [{"id": "a"}, {"id": "a"}]})
    assert result["status"] == "blocked"


def test_invalid_pipeline_is_blocked():
    assert plan_pipeline({"stages": "not-a-list"})["status"] == "blocked"


def test_stage_admission_uses_fail_closed_evidence_gate():
    from pipeline_engine import admit_stage
    from datetime import datetime, timezone

    policy = {"policy_id": "pipeline-v1", "authorized": True,
              "required_evidence": ["checks"], "max_evidence_age_seconds": 60}
    evidence = {"checks": {"status": "satisfied", "observed_at": "2025-12-31T23:59:30Z"}}
    instant = datetime(2026, 1, 1, tzinfo=timezone.utc)
    assert admit_stage(policy, evidence, now=instant)["decision"] == "allow"
    assert admit_stage({**policy, "authorized": False}, evidence, now=instant)["decision"] == "deny"
