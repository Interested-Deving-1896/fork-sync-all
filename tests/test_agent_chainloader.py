from __future__ import annotations
import importlib.util, json
from pathlib import Path
import pytest
ROOT=Path(__file__).resolve().parents[1]
SPEC=importlib.util.spec_from_file_location("agent_chainloader",ROOT/"scripts/agent-chainloader.py")
assert SPEC and SPEC.loader
MODULE=importlib.util.module_from_spec(SPEC); SPEC.loader.exec_module(MODULE)

def base_plan():
 return {"schema_version":1,"limits":{"max_tasks":8,"max_depth":3,"max_fanout":2},
 "agents":{"root":{"enabled":True,"verified":True,"capabilities":["delegate","tool_call"]},
 "worker-a":{"enabled":True,"verified":True,"capabilities":["tool_call"]},
 "worker-b":{"enabled":True,"verified":True,"capabilities":["tool_call"]}},
 "tools":{"repo.read":{"enabled":True,"risk":"read-only"},"workflow.read":{"enabled":True,"risk":"read-only"}},
 "tasks":[{"id":"root-task","agent_id":"root","tools":[],"allowed_tools":["repo.read","workflow.read"],"budget_units":100},
 {"id":"repo-task","agent_id":"worker-a","parent_task_id":"root-task","tools":["repo.read"],"allowed_tools":["repo.read"],"budget_units":40},
 {"id":"workflow-task","agent_id":"worker-b","parent_task_id":"root-task","tools":["workflow.read"],"allowed_tools":["workflow.read"],"budget_units":40}]}

def test_deterministic_read_only_parallel_plan():
 r=MODULE.validate_plan(base_plan())
 assert r["waves"]==[["root-task"],["repo-task","workflow-task"]]
 assert r["mode"]=="plan-only" and not r["execution_started"] and not r["authorization_performed"]

def test_rejects_unverified_agent():
 p=base_plan(); p["agents"]["worker-a"]["verified"]=False
 with pytest.raises(MODULE.PlanError,match="not both enabled and verified"): MODULE.validate_plan(p)

def test_rejects_unknown_agent_and_tool():
 p=base_plan(); p["tasks"][1]["agent_id"]="unknown"
 with pytest.raises(MODULE.PlanError,match="unknown agent"): MODULE.validate_plan(p)
 p=base_plan(); p["tasks"][1]["tools"]=["missing"]; p["tasks"][1]["allowed_tools"]=["missing"]
 with pytest.raises(MODULE.PlanError,match="unknown tool"): MODULE.validate_plan(p)

def test_rejects_mutation_tool_and_mutation_grant():
 p=base_plan(); p["tools"]["repo.read"]["risk"]="mutation"
 with pytest.raises(MODULE.PlanError,match="read-only grants only"): MODULE.validate_plan(p)
 p=base_plan(); p["tools"]["repo.read"]["risk"]="mutation"; p["tasks"][1]["tools"]=[]
 with pytest.raises(MODULE.PlanError,match="read-only grants only"): MODULE.validate_plan(p)

def test_child_cannot_widen_grants_or_budget():
 p=base_plan(); p["tasks"][0]["allowed_tools"]=["repo.read"]; p["tasks"][1]["allowed_tools"]=["repo.read","workflow.read"]
 with pytest.raises(MODULE.PlanError,match="widens its parent"): MODULE.validate_plan(p)
 p=base_plan(); p["tasks"][1]["budget_units"]=101
 with pytest.raises(MODULE.PlanError,match="exceeds its parent's budget"): MODULE.validate_plan(p)
 p=base_plan(); p["tasks"][1]["budget_units"]=60; p["tasks"][2]["budget_units"]=60
 with pytest.raises(MODULE.PlanError,match="exceed the parent budget allocation"): MODULE.validate_plan(p)

def test_requires_delegate_capability_and_bounds_fanout():
 p=base_plan(); p["agents"]["root"]["capabilities"]=["tool_call"]
 with pytest.raises(MODULE.PlanError,match="lacks verified delegate"): MODULE.validate_plan(p)
 p=base_plan(); p["limits"]["max_fanout"]=1
 with pytest.raises(MODULE.PlanError,match="exceeds max_fanout"): MODULE.validate_plan(p)

def test_rejects_cycles_and_depth_overflow():
 p=base_plan(); p["tasks"][0]["depends_on"]=["repo-task"]
 with pytest.raises(MODULE.PlanError,match="contains a cycle"): MODULE.validate_plan(p)
 p=base_plan(); p["agents"]["worker-a"]["capabilities"].append("delegate")
 p["tasks"].append({"id":"third","agent_id":"worker-a","parent_task_id":"repo-task","tools":[],"allowed_tools":["repo.read"],"budget_units":10})
 p["tasks"].append({"id":"fourth","agent_id":"worker-b","parent_task_id":"third","tools":[],"allowed_tools":["repo.read"],"budget_units":5})
 with pytest.raises(MODULE.PlanError,match="exceeds max_depth"): MODULE.validate_plan(p)

def test_rejects_secrets_and_duplicate_ids():
 p=base_plan(); p["auth_token"]="never-accept"
 with pytest.raises(MODULE.PlanError,match="secret-bearing field"): MODULE.validate_plan(p)
 p=base_plan(); p["tasks"][1]["id"]="root-task"
 with pytest.raises(MODULE.PlanError,match="duplicate task"): MODULE.validate_plan(p)

def test_example_plan():
 p=json.loads((ROOT/"examples/agent-chainloader/read-only-fanout.json").read_text())
 assert MODULE.validate_plan(p)["waves"]==[["root-audit"],["inspect-repository","inspect-workflows"]]

def test_rejects_unregistered_grants_and_bearer_token_values():
 p=base_plan(); p["tasks"][0]["allowed_tools"].append("unregistered.tool")
 with pytest.raises(MODULE.PlanError,match="grants an unregistered tool"): MODULE.validate_plan(p)
 p=base_plan(); p["metadata"]="Bearer abcdefghijklmnopqrstuvwxyz123456"
 with pytest.raises(MODULE.PlanError,match="credential-like value"): MODULE.validate_plan(p)


def test_malformed_agent_and_parent_references_raise_plan_error():
 p=base_plan(); p["tasks"][1]["agent_id"]={"unexpected":"object"}
 with pytest.raises(MODULE.PlanError,match="unknown agent"): MODULE.validate_plan(p)
 p=base_plan(); p["tasks"][1]["parent_task_id"]={"unexpected":"object"}
 with pytest.raises(MODULE.PlanError,match="invalid parent_task_id"): MODULE.validate_plan(p)


def test_forward_parent_with_unknown_agent_is_reported_as_plan_error():
 p=base_plan()
 p["tasks"][0]["parent_task_id"]="repo-task"
 p["tasks"][0]["agent_id"]="missing-parent-agent"
 with pytest.raises(MODULE.PlanError,match="unknown agent"): MODULE.validate_plan(p)
