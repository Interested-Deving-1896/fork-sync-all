"""Bounded loop detection and prevention primitives.

The Loop Engine detects repeated operations and unchanged outcomes. It does
not retry, sleep, dispatch, or interrupt a process; callers must honor the
returned decision and retain the operation history.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
import hashlib
import json
from typing import Any, Mapping


class LoopDecision(str, Enum):
    ALLOW = "allow"
    WARN = "warn"
    STOP = "stop"


@dataclass(frozen=True)
class LoopPolicy:
    max_identical_operations: int = 3
    max_unchanged_failures: int = 2

    def __post_init__(self) -> None:
        if self.max_identical_operations < 1 or self.max_unchanged_failures < 1:
            raise ValueError("loop limits must be positive")


@dataclass(frozen=True)
class OperationRecord:
    operation_id: str
    fingerprint: str
    outcome_fingerprint: str | None = None
    failed: bool = False
    changed_state: bool = False


@dataclass(frozen=True)
class LoopAssessment:
    decision: LoopDecision
    identical_count: int
    unchanged_failure_count: int
    reason: str


def fingerprint(operation: str, arguments: Mapping[str, Any]) -> str:
    """Stable SHA-256 fingerprint for a provider-neutral operation payload."""
    canonical = json.dumps(
        {"operation": operation, "arguments": arguments},
        sort_keys=True, separators=(",", ":"), default=str,
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def assess_operation(candidate: OperationRecord, history: list[OperationRecord], policy: LoopPolicy = LoopPolicy()) -> LoopAssessment:
    """Assess a proposed operation against prior records; history is read-only."""
    same = [r for r in history if r.fingerprint == candidate.fingerprint]
    unchanged_failures = [
        r for r in same
        if r.failed and not r.changed_state
        and r.outcome_fingerprint == candidate.outcome_fingerprint
    ]
    identical_count = len(same) + 1
    failure_count = len(unchanged_failures) + (1 if candidate.failed and not candidate.changed_state else 0)
    if failure_count >= policy.max_unchanged_failures:
        return LoopAssessment(LoopDecision.STOP, identical_count, failure_count,
                              "unchanged failure repeated; require a changed input or human review")
    if identical_count >= policy.max_identical_operations:
        return LoopAssessment(LoopDecision.STOP, identical_count, failure_count,
                              "identical operation limit reached")
    if same:
        return LoopAssessment(LoopDecision.WARN, identical_count, failure_count,
                              "operation fingerprint has appeared before")
    return LoopAssessment(LoopDecision.ALLOW, identical_count, failure_count, "no repetition detected")
