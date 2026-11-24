"""Deterministic objective focus and scope evaluation.

The Focus Engine is a read-only planner primitive. It ranks candidate work,
checks objective/scope alignment, and reports checkpoint readiness. It does
not dispatch work or mark external systems complete.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Iterable, Sequence


class FocusState(str, Enum):
    IN_SCOPE = "in_scope"
    OUT_OF_SCOPE = "out_of_scope"
    BLOCKED = "blocked"
    COMPLETE = "complete"


@dataclass(frozen=True)
class Objective:
    objective_id: str
    description: str
    acceptance_criteria: tuple[str, ...]
    priority: int = 3
    dependencies: tuple[str, ...] = ()
    scope_tags: frozenset[str] = frozenset()

    def __post_init__(self) -> None:
        if not self.objective_id.strip():
            raise ValueError("objective_id must be non-empty")
        if not self.description.strip():
            raise ValueError("description must be non-empty")
        if not 1 <= self.priority <= 4:
            raise ValueError("priority must be between 1 and 4")
        if not self.acceptance_criteria or any(not x.strip() for x in self.acceptance_criteria):
            raise ValueError("at least one non-empty acceptance criterion is required")


@dataclass(frozen=True)
class WorkItem:
    work_id: str
    title: str
    tags: frozenset[str] = frozenset()
    dependency_ids: tuple[str, ...] = ()
    blocked: bool = False
    completed: bool = False
    estimated_cost: int = 1

    def __post_init__(self) -> None:
        if not self.work_id.strip() or not self.title.strip():
            raise ValueError("work_id and title must be non-empty")
        if self.estimated_cost < 0:
            raise ValueError("estimated_cost cannot be negative")


@dataclass(frozen=True)
class FocusAssessment:
    work_id: str
    state: FocusState
    score: int
    reasons: tuple[str, ...] = ()


@dataclass(frozen=True)
class Checkpoint:
    objective_id: str
    completed_criteria: tuple[str, ...] = ()
    evidence_ids: tuple[str, ...] = ()

    @property
    def ready(self) -> bool:
        return bool(self.completed_criteria) and bool(self.evidence_ids)


def assess_work(objective: Objective, item: WorkItem, completed_dependencies: Iterable[str] = ()) -> FocusAssessment:
    """Assess scope and readiness without executing or mutating the work item."""
    if item.completed:
        return FocusAssessment(item.work_id, FocusState.COMPLETE, 0, ("already completed",))
    if item.blocked:
        return FocusAssessment(item.work_id, FocusState.BLOCKED, 0, ("explicitly blocked",))
    completed = set(completed_dependencies)
    missing = sorted(set(item.dependency_ids) - completed)
    if missing:
        return FocusAssessment(item.work_id, FocusState.BLOCKED, 0, ("missing dependencies: " + ", ".join(missing),))
    if objective.scope_tags and not (objective.scope_tags & item.tags):
        return FocusAssessment(item.work_id, FocusState.OUT_OF_SCOPE, 0, ("no objective scope-tag match",))
    # Stable, explainable ranking: objective priority dominates; cost is a small penalty.
    score = objective.priority * 100 - min(item.estimated_cost, 99)
    return FocusAssessment(item.work_id, FocusState.IN_SCOPE, score, ("matches active objective scope",))


def rank_work(objective: Objective, items: Sequence[WorkItem], completed_dependencies: Iterable[str] = ()) -> list[FocusAssessment]:
    """Return assessments in deterministic priority order; no dispatch occurs."""
    completed = tuple(completed_dependencies)
    results = [assess_work(objective, item, completed) for item in items]
    return sorted(results, key=lambda x: (x.state != FocusState.IN_SCOPE, -x.score, x.work_id))


def checkpoint_ready(objective: Objective, checkpoint: Checkpoint) -> bool:
    """Require every declared acceptance criterion and evidence references."""
    if checkpoint.objective_id != objective.objective_id or not checkpoint.evidence_ids:
        return False
    return set(objective.acceptance_criteria).issubset(set(checkpoint.completed_criteria))
