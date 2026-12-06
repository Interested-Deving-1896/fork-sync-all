"""Deterministic, provider-neutral context budget planning.

This module plans context slices from caller-supplied measurements. It does not
tokenize text, infer model limits, persist memory, or call external services.
The Context Continuity Engine (#1330) remains the owner of canonical bundles.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Iterable


@dataclass(frozen=True)
class ContextItem:
    item_id: str
    token_cost: int
    priority: int
    required: bool = False
    category: str = "detail"

    def __post_init__(self) -> None:
        if not isinstance(self.item_id, str) or not self.item_id.strip():
            raise ValueError("item_id must be non-empty")
        if isinstance(self.token_cost, bool) or not isinstance(self.token_cost, int) or self.token_cost < 0:
            raise ValueError("token_cost must be a non-negative integer")
        if isinstance(self.priority, bool) or not isinstance(self.priority, int) or self.priority < 0:
            raise ValueError("priority must be a non-negative integer")
        if not isinstance(self.required, bool):
            raise ValueError("required must be a boolean")
        if not isinstance(self.category, str) or not self.category.strip():
            raise ValueError("category must be a non-empty string")


def plan_context(
    items: Iterable[ContextItem],
    *,
    declared_capacity: int,
    reserved_output: int,
    fixed_overhead: int = 0,
) -> dict[str, Any]:
    """Return a deterministic allocation and explicit loss report.

    Lower numeric priority values are selected first. Required items are always
    retained; if they exceed the available budget the result is over_budget
    rather than silently dropping them.
    """
    for name, value in (("declared_capacity", declared_capacity),
                        ("reserved_output", reserved_output),
                        ("fixed_overhead", fixed_overhead)):
        if isinstance(value, bool) or not isinstance(value, int) or value < 0:
            raise ValueError(f"{name} must be a non-negative integer")
    usable = max(0, declared_capacity - reserved_output - fixed_overhead)

    rows = list(items)
    if any(not isinstance(item, ContextItem) for item in rows):
        raise ValueError("items must contain ContextItem values")
    ids = [item.item_id for item in rows]
    if len(ids) != len(set(ids)):
        raise ValueError("item_id values must be unique")

    ordered = sorted(rows, key=lambda x: (not x.required, x.priority, x.item_id))
    selected: list[ContextItem] = []
    omitted: list[ContextItem] = []
    used = 0
    required_total = sum(x.token_cost for x in rows if x.required)
    over_budget = required_total > usable

    for item in ordered:
        if item.required:
            selected.append(item)
            used += item.token_cost
        elif used + item.token_cost <= usable:
            selected.append(item)
            used += item.token_cost
        else:
            omitted.append(item)

    return {
        "status": "over_budget" if over_budget else "planned",
        "capacity": {
            "declared": declared_capacity,
            "reserved_output": reserved_output,
            "fixed_overhead": fixed_overhead,
            "usable_input": usable,
            "selected_input": used,
            "remaining": max(0, usable - used),
        },
        "selected_ids": [x.item_id for x in selected],
        "omitted": [
            {"item_id": x.item_id, "token_cost": x.token_cost,
             "priority": x.priority, "category": x.category,
             "reason": "budget_exceeded"}
            for x in omitted
        ],
        "loss_report": {
            "omitted_count": len(omitted),
            "omitted_ids": [x.item_id for x in omitted],
            "compressed_ids": [],
            "inferred_limits": False,
            "capacity_source": "caller_declared",
        },
        "ordering": "required_then_priority_then_item_id",
    }
