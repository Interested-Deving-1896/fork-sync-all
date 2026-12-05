#!/usr/bin/env python3
"""Offline, plan-only validator for bounded AI-agent delegation graphs."""
from __future__ import annotations
import argparse, json, re, sys
from collections import defaultdict
from pathlib import Path
from typing import Any

SECRET_KEY = re.compile(r"(?i)(?:^|[_-])(?:token|access[_-]?token|refresh[_-]?token|api[_-]?key|password|passwd|secret|private[_-]?key|authorization|cookie|credential)(?:$|[_-])")
SECRET_VALUE = re.compile(r"(?i)(?:bearer\s+[a-z0-9._~+/-]{12,}|gh[pousr]_[a-z0-9]{20,}|-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----)")

class PlanError(ValueError):
    """Unsafe or inconsistent plan."""

def reject_secrets(value: Any, path: str = "$") -> None:
    if isinstance(value, dict):
        for key, child in value.items():
            if isinstance(key, str) and SECRET_KEY.search(key):
                raise PlanError(f"secret-bearing field name is not permitted at {path}.{key}")
            reject_secrets(child, f"{path}.{key}")
    elif isinstance(value, list):
        for i, child in enumerate(value):
            reject_secrets(child, f"{path}[{i}]")
    elif isinstance(value, str) and SECRET_VALUE.search(value):
        raise PlanError(f"credential-like value is not permitted at {path}")

def string_set(value: Any, field: str) -> set[str]:
    if not isinstance(value, list) or any(not isinstance(x, str) or not x for x in value):
        raise PlanError(f"{field} must be an array of non-empty strings")
    result = set(value)
    if len(result) != len(value):
        raise PlanError(f"{field} must not contain duplicates")
    return result

def validate_plan(doc: Any) -> dict[str, Any]:
    if not isinstance(doc, dict) or doc.get("schema_version") != 1:
        raise PlanError("plan must be an object with schema_version: 1")
    reject_secrets(doc)
    limits = doc.get("limits")
    if not isinstance(limits, dict):
        raise PlanError("limits must be an object")
    bounds = {}
    for key in ("max_tasks", "max_depth", "max_fanout"):
        value = limits.get(key)
        if isinstance(value, bool) or not isinstance(value, int) or value < 1:
            raise PlanError(f"limits.{key} must be a positive integer")
        bounds[key] = value
    agents, tools, tasks = doc.get("agents"), doc.get("tools"), doc.get("tasks")
    if not isinstance(agents, dict) or not isinstance(tools, dict):
        raise PlanError("agents and tools must be registry snapshot objects")
    if not isinstance(tasks, list) or not tasks or len(tasks) > bounds["max_tasks"]:
        raise PlanError("tasks must be non-empty and within max_tasks")
    for aid, agent in agents.items():
        if not isinstance(agent, dict) or agent.get("enabled") is not True or agent.get("verified") is not True:
            raise PlanError(f"agent {aid!r} is not both enabled and verified")
        string_set(agent.get("capabilities"), f"agents.{aid}.capabilities")
    for tid, tool in tools.items():
        if not isinstance(tool, dict) or tool.get("enabled") is not True or tool.get("risk") not in {"read-only", "mutation"}:
            raise PlanError(f"tool {tid!r} must be enabled and declare a supported risk")
    by_id = {}
    for task in tasks:
        if not isinstance(task, dict):
            raise PlanError("each task must be an object")
        tid = task.get("id")
        if not isinstance(tid, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}", tid):
            raise PlanError("task IDs must be 1-64 safe identifier characters")
        if tid in by_id:
            raise PlanError(f"duplicate task ID: {tid}")
        by_id[tid] = task
    # Validate every task's agent reference before parent capability lookups.
    # This prevents malformed/unhashable IDs and forward references from
    # escaping as raw TypeError/KeyError exceptions.
    for tid, task in by_id.items():
        aid = task.get("agent_id")
        if not isinstance(aid, str) or aid not in agents:
            raise PlanError(f"task {tid!r} references an unknown agent")

    children, deps_by_id = defaultdict(list), {}
    for tid, task in by_id.items():
        aid = task["agent_id"]
        requested = string_set(task.get("tools", []), f"tasks.{tid}.tools")
        grants = string_set(task.get("allowed_tools", []), f"tasks.{tid}.allowed_tools")
        if not requested.issubset(set(tools)):
            raise PlanError(f"task {tid!r} references an unknown tool")
        if not grants.issubset(set(tools)):
            raise PlanError(f"task {tid!r} grants an unregistered tool")
        if any(tools[tool_id]["risk"] != "read-only" for tool_id in grants):
            raise PlanError("offline Chainloader MVP permits read-only grants only")
        if not requested.issubset(grants):
            raise PlanError(f"task {tid!r} requests tools outside its explicit grant")
        if requested and "tool_call" not in agents[aid]["capabilities"]:
            raise PlanError(f"agent {aid!r} has no verified tool_call capability")
        for tool_id in requested:
            if tool_id not in tools:
                raise PlanError(f"task {tid!r} references an unknown tool")
            if tools[tool_id]["risk"] != "read-only":
                raise PlanError("offline Chainloader MVP permits read-only tools only")
        parent_id = task.get("parent_task_id")
        if parent_id is not None:
            if not isinstance(parent_id, str) or parent_id not in by_id or parent_id == tid:
                raise PlanError(f"task {tid!r} has an invalid parent_task_id")
            parent = by_id[parent_id]
            if "delegate" not in agents[parent["agent_id"]]["capabilities"]:
                raise PlanError(f"parent agent for {tid!r} lacks verified delegate capability")
            parent_grants = string_set(parent.get("allowed_tools", []), f"tasks.{parent_id}.allowed_tools")
            if not grants.issubset(parent_grants):
                raise PlanError(f"task {tid!r} widens its parent's tool grants")
            pb, cb = parent.get("budget_units", 0), task.get("budget_units", 0)
            if any(isinstance(x, bool) or not isinstance(x, int) or x < 0 for x in (pb, cb)):
                raise PlanError("budget_units must be non-negative integers")
            if cb > pb:
                raise PlanError(f"task {tid!r} exceeds its parent's budget")
            children[parent_id].append(tid)
        elif "budget_units" in task:
            value = task["budget_units"]
            if isinstance(value, bool) or not isinstance(value, int) or value < 0:
                raise PlanError(f"task {tid!r} budget_units must be a non-negative integer")
        deps = string_set(task.get("depends_on", []), f"tasks.{tid}.depends_on")
        if tid in deps or any(dep not in by_id for dep in deps):
            raise PlanError(f"task {tid!r} has an invalid dependency")
        deps_by_id[tid] = deps
    for parent_id, child_ids in children.items():
        if len(child_ids) > bounds["max_fanout"]:
            raise PlanError(f"task {parent_id!r} exceeds max_fanout")
        allocated = sum(by_id[child_id].get("budget_units", 0) for child_id in child_ids)
        parent_budget = by_id[parent_id].get("budget_units", 0)
        if allocated > parent_budget:
            raise PlanError(f"children of task {parent_id!r} exceed the parent budget allocation")
    outgoing, indegree = defaultdict(set), {tid: 0 for tid in by_id}
    for tid, deps in deps_by_id.items():
        predecessors = set(deps)
        parent = by_id[tid].get("parent_task_id")
        if parent:
            predecessors.add(parent)
        for predecessor in predecessors:
            if tid not in outgoing[predecessor]:
                outgoing[predecessor].add(tid)
                indegree[tid] += 1
    ready = sorted(tid for tid, degree in indegree.items() if degree == 0)
    waves, depth, visited = [], {tid: 1 for tid in ready}, 0
    while ready:
        wave, next_ready = ready, []
        waves.append(wave)
        for tid in wave:
            visited += 1
            for child in sorted(outgoing[tid]):
                depth[child] = max(depth.get(child, 1), depth[tid] + 1)
                indegree[child] -= 1
                if indegree[child] == 0:
                    next_ready.append(child)
        ready = sorted(next_ready)
    if visited != len(by_id):
        raise PlanError("delegation/dependency graph contains a cycle")
    if max(depth.values(), default=0) > bounds["max_depth"]:
        raise PlanError("delegation graph exceeds max_depth")
    return {"ok": True, "mode": "plan-only", "schema_version": 1, "task_count": len(by_id),
            "waves": waves, "task_depth": dict(sorted(depth.items())),
            "execution_started": False, "authorization_performed": False,
            "note": "Plan validation is not authorization and does not invoke agents or tools."}

def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("plan", type=Path, help="JSON plan file, or - for stdin")
    args = parser.parse_args()
    try:
        if str(args.plan) == "-":
            raw = json.load(sys.stdin)
        else:
            with args.plan.open(encoding="utf-8") as handle:
                raw = json.load(handle)
        result = validate_plan(raw)
    except (OSError, json.JSONDecodeError, PlanError) as exc:
        print(json.dumps({"ok": False, "error": str(exc)}, sort_keys=True))
        return 1
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
