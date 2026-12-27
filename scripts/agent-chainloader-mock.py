#!/usr/bin/env python3
"""Deterministic mock-only adapter harness for Chainloader contract tests.

This module never imports provider SDKs, opens sockets, reads credentials, or
executes shell commands. It accepts only in-memory mock adapters.
"""
from __future__ import annotations

from typing import Any, Protocol


class AdapterError(RuntimeError):
    pass


class AgentAdapter(Protocol):
    def invoke(self, *, task: dict[str, Any], attempt: int) -> dict[str, Any]: ...


class ToolAdapter(Protocol):
    def invoke(self, *, tool_id: str, arguments: dict[str, Any]) -> dict[str, Any]: ...


class MockAgentAdapter:
    """Scripted responses keyed by task ID; useful for deterministic tests."""
    def __init__(self, responses: dict[str, list[dict[str, Any]]]):
        self.responses = responses
        self.calls: list[tuple[str, int]] = []

    def invoke(self, *, task: dict[str, Any], attempt: int) -> dict[str, Any]:
        task_id = task["id"]
        self.calls.append((task_id, attempt))
        scripted = self.responses.get(task_id, [{"status": "completed", "output": {}}])
        index = min(attempt - 1, len(scripted) - 1)
        response = scripted[index]
        if not isinstance(response, dict) or response.get("status") not in {
            "completed", "failed", "timeout", "cancelled"
        }:
            raise AdapterError("mock agent returned an invalid contract response")
        return dict(response)


class MockToolAdapter:
    """Returns configured values and records calls; has no external side effects."""
    def __init__(self, responses: dict[str, dict[str, Any]]):
        self.responses = responses
        self.calls: list[tuple[str, dict[str, Any]]] = []

    def invoke(self, *, tool_id: str, arguments: dict[str, Any]) -> dict[str, Any]:
        self.calls.append((tool_id, dict(arguments)))
        if tool_id not in self.responses:
            raise AdapterError(f"no mock response configured for tool {tool_id!r}")
        return dict(self.responses[tool_id])


def execute_mock_plan(
    plan: dict[str, Any],
    *,
    agent_adapter: MockAgentAdapter,
    tool_adapter: MockToolAdapter,
    max_attempts: int = 1,
    cancelled: bool = False,
) -> dict[str, Any]:
    """Run a validated plan against mocks only; never a production executor."""
    if type(agent_adapter) is not MockAgentAdapter or type(tool_adapter) is not MockToolAdapter:
        raise AdapterError("mock harness accepts MockAgentAdapter and MockToolAdapter only")
    if isinstance(max_attempts, bool) or not isinstance(max_attempts, int) or not 1 <= max_attempts <= 3:
        raise AdapterError("max_attempts must be an integer from 1 to 3")
    if cancelled:
        return {"mode": "mock", "status": "cancelled", "results": [], "side_effects": False}

    # Import locally to keep the validator independently usable.
    from importlib.util import module_from_spec, spec_from_file_location
    from pathlib import Path
    spec = spec_from_file_location("agent_chainloader_validator", Path(__file__).with_name("agent-chainloader.py"))
    if not spec or not spec.loader:
        raise AdapterError("cannot load plan validator")
    validator = module_from_spec(spec)
    spec.loader.exec_module(validator)
    validated = validator.validate_plan(plan)

    tasks = {task["id"]: task for task in plan["tasks"]}
    results: list[dict[str, Any]] = []
    completed: set[str] = set()
    for wave in validated["waves"]:
        for task_id in wave:
            task = tasks[task_id]
            parent = task.get("parent_task_id")
            deps = set(task.get("depends_on", []))
            if parent and parent not in completed or not deps.issubset(completed):
                results.append({"task_id": task_id, "status": "blocked"})
                continue
            if cancelled:
                results.append({"task_id": task_id, "status": "cancelled"})
                continue
            tool_results = {}
            for tool_id in task.get("tools", []):
                tool_results[tool_id] = tool_adapter.invoke(tool_id=tool_id, arguments={"task_id": task_id})
            final = {"status": "failed"}
            for attempt in range(1, max_attempts + 1):
                final = agent_adapter.invoke(task={**task, "mock_tool_results": tool_results}, attempt=attempt)
                if final["status"] != "timeout":
                    break
            status = final["status"]
            results.append({"task_id": task_id, "status": status, "output": final.get("output", {})})
            if status == "completed":
                completed.add(task_id)
    overall = "completed" if len(completed) == len(tasks) else (
        "partial" if completed else "failed"
    )
    return {
        "mode": "mock",
        "status": overall,
        "results": results,
        "side_effects": False,
        "authorization_performed": False,
        "note": "Mock contract execution only; no production agent or tool was invoked.",
    }
