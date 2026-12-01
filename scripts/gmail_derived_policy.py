"""Offline policy primitives derived from Chromium community guidance.

This module is intentionally side-effect free. It does not enqueue jobs, call
providers, inspect credentials, or change repository/workflow schedules.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, time, timedelta
from enum import Enum
from typing import Optional
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError


class WorkClass(str, Enum):
    CRITICAL = "critical"
    HIGH = "high"
    NORMAL = "normal"
    DEFERRABLE = "deferrable"


class SchedulingAction(str, Enum):
    RUN_NOW = "run_now"
    DEFER = "defer"
    REJECT = "reject"


def work_class_for_priority_tier(tier: int, *, explicitly_deferrable: bool = False) -> WorkClass:
    """Map FSA's canonical 1–4 tiers without treating every tier-4 job as deferrable."""
    if tier == 1:
        return WorkClass.CRITICAL
    if tier == 2:
        return WorkClass.HIGH
    if tier == 3:
        return WorkClass.NORMAL
    if tier == 4:
        return WorkClass.DEFERRABLE if explicitly_deferrable else WorkClass.NORMAL
    raise ValueError("priority tier must be an integer from 1 through 4")


@dataclass(frozen=True)
class QuietWindow:
    timezone: str
    start: time
    end: time
    weekdays: frozenset[int] = frozenset(range(7))

    def __post_init__(self) -> None:
        if self.start == self.end:
            raise ValueError("quiet window start and end must differ")
        if not self.weekdays or any(day < 0 or day > 6 for day in self.weekdays):
            raise ValueError("weekdays must contain one or more values from 0 (Monday) to 6 (Sunday)")

    def zone(self) -> ZoneInfo:
        try:
            return ZoneInfo(self.timezone)
        except ZoneInfoNotFoundError as exc:
            raise ValueError(f"unknown IANA timezone: {self.timezone}") from exc


@dataclass(frozen=True)
class ScheduleDecision:
    action: SchedulingAction
    run_at: Optional[datetime]
    reason: str


def _inside_window(local: datetime, window: QuietWindow) -> bool:
    current = local.timetz().replace(tzinfo=None)
    if window.start < window.end:
        return local.weekday() in window.weekdays and window.start <= current < window.end
    # For the after-midnight portion, eligibility belongs to the previous
    # day's window (e.g. Monday 22:00–Tuesday 02:00).
    if current >= window.start:
        return local.weekday() in window.weekdays
    if current < window.end:
        previous_weekday = (local.weekday() - 1) % 7
        return previous_weekday in window.weekdays
    return False


def next_window_start(now: datetime, window: QuietWindow) -> datetime:
    """Return the next quiet-window start, preserving IANA DST semantics."""
    if now.tzinfo is None:
        raise ValueError("now must be timezone-aware")
    zone = window.zone()
    local_now = now.astimezone(zone)
    for day_offset in range(0, 9):
        candidate_date = local_now.date() + timedelta(days=day_offset)
        if candidate_date.weekday() not in window.weekdays:
            continue
        candidate = datetime.combine(candidate_date, window.start, tzinfo=zone)
        if candidate > local_now:
            return candidate
    raise ValueError("quiet window has no eligible day in the next eight days")


def schedule_work(
    work_class: WorkClass,
    now: datetime,
    window: QuietWindow,
    *,
    deadline: Optional[datetime] = None,
    max_deferral: timedelta = timedelta(hours=24),
    capacity_available: bool = True,
) -> ScheduleDecision:
    """Make a deterministic scheduling recommendation; never performs dispatch."""
    if now.tzinfo is None:
        raise ValueError("now must be timezone-aware")
    if deadline is not None and deadline.tzinfo is None:
        raise ValueError("deadline must be timezone-aware")
    if max_deferral < timedelta(0):
        raise ValueError("max_deferral cannot be negative")

    # Safety/incident/mandatory work must not be delayed by quiet-hours policy.
    if work_class in (WorkClass.CRITICAL, WorkClass.HIGH):
        return ScheduleDecision(SchedulingAction.RUN_NOW, now, "priority work is never deferred")
    if _inside_window(now.astimezone(window.zone()), window):
        if capacity_available:
            return ScheduleDecision(SchedulingAction.RUN_NOW, now, "inside configured quiet window and capacity is available")
        return ScheduleDecision(SchedulingAction.DEFER, now + timedelta(minutes=5), "capacity unavailable; retry at a bounded interval")
    if work_class != WorkClass.DEFERRABLE:
        return ScheduleDecision(SchedulingAction.RUN_NOW, now, "normal work is not implicitly deferrable")

    candidate = next_window_start(now, window)
    if candidate - now > max_deferral:
        return ScheduleDecision(SchedulingAction.REJECT, None, "next quiet window exceeds maximum deferral")
    if deadline is not None and candidate >= deadline:
        return ScheduleDecision(SchedulingAction.REJECT, None, "next quiet window would miss the deadline")
    return ScheduleDecision(SchedulingAction.DEFER, candidate, "deferrable work scheduled for configured quiet window")


class EntitlementState(str, Enum):
    AVAILABLE = "available"
    UNAVAILABLE = "unavailable"
    NOT_ENTITLED = "not_entitled"
    PENDING_VERIFICATION = "pending_verification"


class IntegrationState(str, Enum):
    SUPPORTED = "supported"
    DOCUMENTED_ONLY = "documented_only"
    UNSUPPORTED = "unsupported"


@dataclass(frozen=True)
class ProviderEntitlement:
    provider: str
    product: str
    model: str
    harness: str
    agent: str
    runner: str
    owner: str
    state: EntitlementState
    integration: IntegrationState
    secret_reference: Optional[str] = None
    evidence_at: Optional[datetime] = None
    max_evidence_age: timedelta = timedelta(days=30)


def entitlement_usable(record: ProviderEntitlement, now: datetime) -> tuple[bool, str]:
    """Require explicit, fresh entitlement and supported integration evidence."""
    if now.tzinfo is None:
        raise ValueError("now must be timezone-aware")
    required = (record.provider, record.product, record.model, record.harness,
                record.agent, record.runner, record.owner)
    if any(not value or value == "unknown" for value in required):
        return False, "provider identity or entitlement owner is incomplete"
    if record.state != EntitlementState.AVAILABLE:
        return False, f"entitlement state is {record.state.value}"
    if record.integration != IntegrationState.SUPPORTED:
        return False, f"integration state is {record.integration.value}"
    if record.evidence_at is None or record.evidence_at.tzinfo is None:
        return False, "fresh entitlement evidence is missing"
    if record.max_evidence_age < timedelta(0):
        return False, "maximum entitlement evidence age cannot be negative"
    age = now - record.evidence_at
    if age < timedelta(0) or age > record.max_evidence_age:
        return False, "entitlement evidence is stale or future-dated"
    if not record.secret_reference:
        return False, "credential reference is missing (secret values are never accepted)"
    if "=" in record.secret_reference or "Bearer " in record.secret_reference:
        return False, "credential reference looks like a secret value; store references only"
    return True, "explicit entitlement and supported integration are verified"


@dataclass(frozen=True)
class ReviewerEvidence:
    scope: str = ""
    rationale: str = ""
    source_revision: str = ""
    test_evidence: str = ""
    compatibility: str = ""
    known_risks: str = ""
    unresolved_blockers: str = ""
    human_reviewer: str = ""


@dataclass(frozen=True)
class ReadinessResult:
    ready: bool
    missing: tuple[str, ...]


def reviewer_readiness(evidence: ReviewerEvidence) -> ReadinessResult:
    """Require author-supplied review evidence and an accountable human reviewer."""
    required = (
        "scope", "rationale", "source_revision", "test_evidence",
        "compatibility", "known_risks", "unresolved_blockers", "human_reviewer",
    )
    missing = tuple(field for field in required if not getattr(evidence, field).strip())
    return ReadinessResult(not missing, missing)
