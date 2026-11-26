from __future__ import annotations

import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("ai_execution_plan", ROOT / "scripts" / "ai-execution-plan.py")
assert SPEC and SPEC.loader
PLANNER = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(PLANNER)


def docs(status="documented-only"):
    return (
        {"schema_version": 1, "profiles": [{"id": "cohere-north-mini-code", "kind": "coding-model"}]},
        {"schema_version": 1, "harnesses": [{"id": "opencode", "status": status, "capabilities": ["terminal", "git-workspace"]}]},
        {"schema_version": 1, "backends": [{"id": "local-process", "status": "supported", "execution_mode": "local-process", "capabilities": ["terminal", "git-workspace"]}]},
        {"schema_version": 1, "profiles": [{"id": "runner-cohere", "agent_profile_id": "cohere-north-mini-code", "backend_id": "local-process", "harness_ids": ["opencode"], "status": "supported", "capabilities": ["terminal", "git-workspace"]}]},
        {"schema_version": 1, "task": {"agent_profile_id": "cohere-north-mini-code", "required_capabilities": ["terminal", "git-workspace"], "requested_harness_ids": ["opencode"], "requested_runner_profile_ids": ["runner-cohere"]}},
    )


def test_documented_harness_is_plan_only_not_executable():
    result = PLANNER.plan_execution(*docs())
    assert result["plan_only"] is True
    assert result["execution_performed"] is False
    assert result["eligible_count"] == 0
    assert result["status"] == "blocked-no-verified-execution-path"
    assert "harness_documented-only" in result["candidates"][0]["reason_codes"]


def test_only_fully_supported_compatible_path_is_eligible():
    result = PLANNER.plan_execution(*docs(status="supported"))
    assert result["eligible_count"] == 1
    assert result["candidates"][0]["eligible"] is True
    assert result["candidates"][0]["negotiated_capabilities"] == ["git-workspace", "terminal"]
    assert result["execution_performed"] is False


def test_missing_runner_capability_blocks_path():
    inputs = list(docs(status="supported"))
    inputs[3] = {"schema_version": 1, "profiles": [{"id": "runner-cohere", "agent_profile_id": "cohere-north-mini-code", "backend_id": "local-process", "harness_ids": ["opencode"], "status": "supported", "capabilities": ["terminal"]}]}
    result = PLANNER.plan_execution(*inputs)
    assert result["eligible_count"] == 0
    assert any(code.startswith("missing_capabilities:git-workspace") for code in result["candidates"][0]["reason_codes"])


def test_unknown_harness_reference_is_rejected():
    inputs = list(docs(status="supported"))
    inputs[4]["task"]["requested_harness_ids"] = ["unknown"]
    try:
        PLANNER.plan_execution(*inputs)
    except ValueError as exc:
        assert "unknown requested harnesses" in str(exc)
    else:
        raise AssertionError("unknown harness was accepted")


def test_duplicate_registry_ids_are_rejected():
    inputs = list(docs())
    inputs[1]["harnesses"].append(dict(inputs[1]["harnesses"][0]))
    try:
        PLANNER.plan_execution(*inputs)
    except ValueError as exc:
        assert "duplicate harnesses id" in str(exc)
    else:
        raise AssertionError("duplicate harness ID was accepted")


def test_each_agent_product_has_a_logical_runner_profile():
    import json
    agents = json.loads((ROOT / "config" / "agent-capability-profiles.json").read_text(encoding="utf-8"))
    runners = json.loads((ROOT / "config" / "ai-runner-profiles.json").read_text(encoding="utf-8"))
    agent_ids = {row["id"] for row in agents["profiles"] if row.get("kind") != "model-provider"}
    runner_ids = {row["agent_profile_id"] for row in runners["profiles"]}
    assert agent_ids <= runner_ids


def test_chatgpt_remote_is_separate_and_pending():
    import json
    agents = json.loads((ROOT / "config" / "agent-capability-profiles.json").read_text(encoding="utf-8"))
    runners = json.loads((ROOT / "config" / "ai-runner-profiles.json").read_text(encoding="utf-8"))
    remote = next(row for row in agents["profiles"] if row["id"] == "chatgpt-remote")
    runner = next(row for row in runners["profiles"] if row["id"] == "runner-chatgpt-remote")
    assert remote["kind"] == "remote-agent-surface"
    assert remote["evidence_status"] == "pending"
    assert runner["agent_profile_id"] == "chatgpt-remote"
    assert runner["status"] == "pending"
