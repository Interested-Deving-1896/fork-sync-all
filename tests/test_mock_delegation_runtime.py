from __future__ import annotations
import importlib.util
import json
from pathlib import Path
import pytest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("mock_delegation_runtime", ROOT / "scripts/mock-delegation-runtime.py")
assert spec and spec.loader
runtime = importlib.util.module_from_spec(spec)
spec.loader.exec_module(runtime)


def plan():
    return {
        "schema_version": 1,
        "limits": {"max_tasks": 3, "max_depth": 2, "max_fanout": 2},
        "agents": {
            "root": {"enabled": True, "verified": True, "capabilities": ["delegate"]},
            "worker": {"enabled": True, "verified": True, "capabilities": ["tool_call"]}
        },
        "tools": {"metadata.read": {"enabled": True, "risk": "read-only"}},
        "tasks": [
            {"id": "root", "agent_id": "root", "tools": [], "allowed_tools": ["metadata.read"]},
            {"id": "worker-task", "agent_id": "worker", "parent_task_id": "root",
             "tools": ["metadata.read"], "allowed_tools": ["metadata.read"]}
        ]
    }


def test_runtime_runs_mock_delegation_and_emits_stable_events():
    fixtures = {"schema_version": 1, "agents": {}, "tools": {"metadata.read": {"fixture": True}}}
    a = runtime.run_mock_runtime(plan(), fixtures)
    b = runtime.run_mock_runtime(plan(), fixtures)
    assert a == b
    assert a["status"] == "completed"
    assert [e["event"] for e in a["events"]] == ["task_completed", "task_completed"]
    assert a["tool_calls"] == [{"tool_id": "metadata.read", "arguments": {"task_id": "worker-task"}}]
    assert a["side_effects"] is False
    assert a["authorization_performed"] is False
    assert a["production_adapters_loaded"] is False


def test_runtime_propagates_failure_and_blocks_delegated_child():
    fixtures = {"schema_version": 1, "agents": {"root": [{"status": "failed"}]}, "tools": {"metadata.read": {"fixture": True}}}
    result = runtime.run_mock_runtime(plan(), fixtures)
    assert result["status"] == "failed"
    assert result["results"][1]["status"] == "blocked"


def test_runtime_rejects_bad_fixture_contract():
    with pytest.raises(runtime.RuntimeErrorSafe):
        runtime.run_mock_runtime(plan(), {"schema_version": 1, "agents": {"root": {}}, "tools": {}})


def test_runtime_rejects_invalid_plan_before_invocation():
    p = plan()
    p["tasks"][0]["allowed_tools"] = []
    with pytest.raises(ValueError, match="widens"):
        runtime.run_mock_runtime(p, {"schema_version": 1, "agents": {}, "tools": {}})


def test_runtime_rejects_unknown_fixture_ids_and_non_boolean_cancellation():
    with pytest.raises(runtime.RuntimeErrorSafe, match="known task IDs"):
        runtime.run_mock_runtime(plan(), {"schema_version": 1, "agents": {"typo": []}})
    with pytest.raises(runtime.RuntimeErrorSafe, match="cancelled must be a boolean"):
        runtime.run_mock_runtime(plan(), {"schema_version": 1, "cancelled": "false"})
    with pytest.raises(runtime.RuntimeErrorSafe, match="non-empty response arrays"):
        runtime.run_mock_runtime(plan(), {"schema_version": 1, "agents": {"root": []}, "tools": {"metadata.read": {}}})


def test_committed_example_runs_against_its_companion_plan():
    plan_doc = json.loads((ROOT / "examples/agent-chainloader/read-only-fanout.json").read_text())
    fixtures = json.loads((ROOT / "examples/mock-delegation-runtime/fixtures.json").read_text())
    result = runtime.run_mock_runtime(plan_doc, fixtures)
    assert result["status"] == "completed"
    assert [call["tool_id"] for call in result["tool_calls"]] == [
        "repository.metadata.read", "workflow.runs.read"
    ]
