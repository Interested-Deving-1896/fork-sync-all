#!/usr/bin/env python3
"""Agnostic mock-only delegation runtime for deterministic FSA contract runs.

This runtime composes the Chainloader plan validator and mock adapter harness.
It accepts JSON fixtures only and has no production adapter or network path.
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import sys
from pathlib import Path
from typing import Any


class RuntimeErrorSafe(ValueError):
    """Invalid mock runtime input."""


def _load_sibling(filename: str, module_name: str):
    path = Path(__file__).with_name(filename)
    spec = importlib.util.spec_from_file_location(module_name, path)
    if not spec or not spec.loader:
        raise RuntimeErrorSafe(f"cannot load {filename}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def run_mock_runtime(plan: Any, fixtures: Any) -> dict[str, Any]:
    """Execute one deterministic mock run and return an ordered event record."""
    if not isinstance(fixtures, dict) or fixtures.get("schema_version") != 1:
        raise RuntimeErrorSafe("fixtures must be an object with schema_version: 1")
    agents = fixtures.get("agents", {})
    tools = fixtures.get("tools", {})
    if not isinstance(agents, dict) or not isinstance(tools, dict):
        raise RuntimeErrorSafe("fixtures agents and tools must be objects")
    if any(not isinstance(k, str) or not isinstance(v, list) for k, v in agents.items()):
        raise RuntimeErrorSafe("each agent fixture must map an agent ID to a response array")
    if any(not isinstance(k, str) or not isinstance(v, dict) for k, v in tools.items()):
        raise RuntimeErrorSafe("each tool fixture must map a tool ID to one response object")

    harness = _load_sibling("agent-chainloader-mock.py", "fsa_chainloader_mock_runtime")
    agent_adapter = harness.MockAgentAdapter(agents)
    tool_adapter = harness.MockToolAdapter(tools)
    result = harness.execute_mock_plan(
        plan, agent_adapter=agent_adapter, tool_adapter=tool_adapter,
        max_attempts=fixtures.get("max_attempts", 1),
        cancelled=fixtures.get("cancelled", False),
    )

    events = []
    for item in result.get("results", []):
        events.append({
            "sequence": len(events) + 1,
            "task_id": item["task_id"],
            "event": "task_" + item["status"],
        })
    return {
        "runtime": "agnostic-mock-only-delegation-runtime",
        "runtime_version": 1,
        "status": result["status"],
        "events": events,
        "results": result.get("results", []),
        "agent_calls": [
            {"task_id": task_id, "attempt": attempt}
            for task_id, attempt in agent_adapter.calls
        ],
        "tool_calls": [
            {"tool_id": tool_id, "arguments": arguments}
            for tool_id, arguments in tool_adapter.calls
        ],
        "side_effects": False,
        "authorization_performed": False,
        "production_adapters_loaded": False,
        "note": "Deterministic mock fixtures only; this result is not authorization or production execution.",
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("plan", type=Path)
    parser.add_argument("fixtures", type=Path)
    args = parser.parse_args()
    try:
        with args.plan.open(encoding="utf-8") as handle:
            plan = json.load(handle)
        with args.fixtures.open(encoding="utf-8") as handle:
            fixtures = json.load(handle)
        output = run_mock_runtime(plan, fixtures)
    except (OSError, json.JSONDecodeError, RuntimeErrorSafe, ValueError) as exc:
        print(json.dumps({"ok": False, "error": str(exc)}, sort_keys=True), file=sys.stderr)
        return 1
    print(json.dumps(output, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
