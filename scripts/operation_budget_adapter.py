"""Read-only bridge to the canonical provider-neutral agent budget governor.

This adapter evaluates a caller-supplied state snapshot using the existing
budget policy/state machine. It never observes providers, writes governor
state, updates repository variables, or controls agent executions.
"""
from __future__ import annotations

import importlib.util
from pathlib import Path
from typing import Any, Mapping


class BudgetAdapterError(ValueError):
    """The supplied budget request cannot be evaluated safely."""


def _load_governor():
    root = Path(__file__).resolve().parents[1]
    path = root / "scripts" / "agent-budget-governor.py"
    spec = importlib.util.spec_from_file_location("fsa_agent_budget_governor", path)
    if spec is None or spec.loader is None:
        raise BudgetAdapterError("canonical agent budget governor is unavailable")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return root, module


def evaluate_budget_check(request: Mapping[str, Any]) -> dict[str, Any]:
    """Evaluate a budget snapshot without persisting state or invoking providers."""
    if not isinstance(request, Mapping):
        raise BudgetAdapterError("budget_check must be an object")
    provider = request.get("provider")
    if not isinstance(provider, str) or not provider.strip():
        raise BudgetAdapterError("budget_check.provider is required")
    state = request.get("state")
    if state is not None and not isinstance(state, Mapping):
        raise BudgetAdapterError("budget_check.state must be an object or null")

    root, governor = _load_governor()
    config = governor.load_yaml(root / "config" / "agent-budget.yml")
    provider = provider.strip()
    policy = governor.provider_policy(config, provider)
    task = request.get("task")
    if task is not None and (not isinstance(task, str) or not task.strip()):
        raise BudgetAdapterError("budget_check.task must be a non-empty string")
    required_units = request.get("required_units")
    required, normalized_task = governor.required_for(
        config, provider, task.strip() if isinstance(task, str) else None,
        required_units,
    )
    normalized_state = governor.validate_state(state, policy) if state is not None else None
    decision = governor.decision_for(
        normalized_state, policy, required, normalized_task, governor.utc_now()
    )
    return {
        **decision,
        "authority": {
            "read_only": True,
            "state_mutated": False,
            "provider_observed": False,
            "agent_control_performed": False,
            "canonical_governor": "scripts/agent-budget-governor.py",
        },
    }
