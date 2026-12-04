from __future__ import annotations
import importlib.util
from pathlib import Path
import pytest

ROOT = Path(__file__).resolve().parents[1]

def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module

validator = load("chainloader_validator", ROOT / "scripts/agent-chainloader.py")
mock = load("chainloader_mock", ROOT / "scripts/agent-chainloader-mock.py")

def plan():
    return {
        "schema_version": 1,
        "limits": {"max_tasks": 4, "max_depth": 2, "max_fanout": 2},
        "agents": {
            "root": {"enabled": True, "verified": True, "capabilities": ["delegate"]},
            "worker": {"enabled": True, "verified": True, "capabilities": []},
        },
        "tools": {"metadata.read": {"enabled": True, "risk": "read-only"}},
        "tasks": [
            {"id": "root", "agent_id": "root", "tools": [], "allowed_tools": ["metadata.read"]},
            {"id": "child", "agent_id": "worker", "parent_task_id": "root", "tools": [], "allowed_tools": []},
        ],
    }

def test_mock_fanout_executes_in_dependency_order_without_side_effects():
    agents = mock.MockAgentAdapter({})
    tools = mock.MockToolAdapter({})
    result = mock.execute_mock_plan(plan(), agent_adapter=agents, tool_adapter=tools)
    assert result["status"] == "completed"
    assert [item["task_id"] for item in result["results"]] == ["root", "child"]
    assert result["side_effects"] is False
    assert result["authorization_performed"] is False

def test_timeout_retries_are_bounded_and_deterministic():
    agents = mock.MockAgentAdapter({"root": [
        {"status": "timeout"}, {"status": "completed", "output": {"ok": True}}
    ]})
    result = mock.execute_mock_plan(plan(), agent_adapter=agents,
        tool_adapter=mock.MockToolAdapter({}), max_attempts=2)
    assert result["status"] == "completed"
    assert agents.calls[:2] == [("root", 1), ("root", 2)]

def test_failed_parent_blocks_child():
    agents = mock.MockAgentAdapter({"root": [{"status": "failed"}]})
    result = mock.execute_mock_plan(plan(), agent_adapter=agents,
        tool_adapter=mock.MockToolAdapter({}))
    assert result["status"] == "failed"
    assert result["results"][1]["status"] == "blocked"

def test_cancellation_prevents_all_adapter_calls():
    agents = mock.MockAgentAdapter({})
    tools = mock.MockToolAdapter({})
    result = mock.execute_mock_plan(plan(), agent_adapter=agents,
        tool_adapter=tools, cancelled=True)
    assert result["status"] == "cancelled"
    assert not agents.calls and not tools.calls

def test_only_exact_mock_adapters_are_accepted():
    class ProductionLike:
        def invoke(self, **kwargs):
            raise AssertionError("must never be called")
    with pytest.raises(mock.AdapterError, match="MockAgentAdapter"):
        mock.execute_mock_plan(plan(), agent_adapter=ProductionLike(),
            tool_adapter=mock.MockToolAdapter({}))

def test_tool_contract_is_mocked_and_recorded():
    p = plan()
    p["tools"] = {"metadata.read": {"enabled": True, "risk": "read-only"}}
    p["agents"]["worker"]["capabilities"] = ["tool_call"]
    p["tasks"][1]["tools"] = ["metadata.read"]
    p["tasks"][1]["allowed_tools"] = ["metadata.read"]
    tools = mock.MockToolAdapter({"metadata.read": {"name": "fixture"}})
    result = mock.execute_mock_plan(p, agent_adapter=mock.MockAgentAdapter({}), tool_adapter=tools)
    assert result["status"] == "completed"
    assert tools.calls == [("metadata.read", {"task_id": "child"})]
