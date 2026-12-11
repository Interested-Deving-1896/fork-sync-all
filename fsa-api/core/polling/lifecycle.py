"""Deterministic, side-effect-free polling lifecycle and resume planning.

This module does not schedule work, persist checkpoints, or contact providers.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from enum import Enum
import hashlib
import json
import re
from typing import Optional

from engine import PollPolicy, PollState, next_delay_seconds


class PollLifecycle(str, Enum):
    PAUSED = "paused"
    IN_PROGRESS = "in_progress"
    EXHAUSTED = "exhausted"
    DUE = "due"
    WAITING = "waiting"


@dataclass(frozen=True)
class PollCheckpoint:
    target_id: str
    consecutive_failures: int = 0
    last_attempt_at: Optional[datetime] = None
    lease_expires_at: Optional[datetime] = None
    cursor: Optional[str] = None
    paused: bool = False


@dataclass(frozen=True)
class PollPlan:
    target_id: str
    lifecycle: PollLifecycle
    due_at: Optional[datetime]
    cursor: Optional[str]
    idempotency_key: str


def _aware_utc(value: datetime, field: str) -> datetime:
    if value.tzinfo is None:
        raise ValueError(f"{field} must be timezone-aware")
    return value.astimezone(timezone.utc)


def observation_idempotency_key(target_id: str, observed_at: datetime, digest: str) -> str:
    """Stable identity for one normalized observation; contains no payload/secrets."""
    if not target_id or not isinstance(digest, str) or not re.fullmatch(r"[a-fA-F0-9]{64}", digest):
        raise ValueError("target_id and a 64-character SHA-256 digest are required")
    stamp = _aware_utc(observed_at, "observed_at").isoformat()
    material = json.dumps([target_id, stamp, digest], separators=(",", ":"))
    return hashlib.sha256(material.encode("utf-8")).hexdigest()


def plan_poll(policy: PollPolicy, checkpoint: PollCheckpoint, now: datetime) -> PollPlan:
    """Return a lifecycle decision without acquiring a lease or doing I/O."""
    policy.validate()
    current = _aware_utc(now, "now")
    if not isinstance(checkpoint.target_id, str) or not checkpoint.target_id.strip():
        raise ValueError("target_id is required")
    if isinstance(checkpoint.consecutive_failures, bool) or not isinstance(checkpoint.consecutive_failures, int) or checkpoint.consecutive_failures < 0:
        raise ValueError("consecutive_failures must be a non-negative integer")
    if checkpoint.cursor is not None and not isinstance(checkpoint.cursor, str):
        raise ValueError("cursor must be an opaque string or None")
    if checkpoint.last_attempt_at is not None:
        _aware_utc(checkpoint.last_attempt_at, "last_attempt_at")
    if checkpoint.lease_expires_at is not None:
        _aware_utc(checkpoint.lease_expires_at, "lease_expires_at")

    key = hashlib.sha256(checkpoint.target_id.encode("utf-8")).hexdigest()
    if checkpoint.paused:
        return PollPlan(checkpoint.target_id, PollLifecycle.PAUSED, None, checkpoint.cursor, key)
    if checkpoint.lease_expires_at is not None:
        lease_end = _aware_utc(checkpoint.lease_expires_at, "lease_expires_at")
        if lease_end > current:
            return PollPlan(checkpoint.target_id, PollLifecycle.IN_PROGRESS, lease_end, checkpoint.cursor, key)
    if policy.max_failures > 0 and checkpoint.consecutive_failures >= policy.max_failures:
        return PollPlan(checkpoint.target_id, PollLifecycle.EXHAUSTED, None, checkpoint.cursor, key)

    if checkpoint.last_attempt_at is None:
        due_at = current
    else:
        attempted = _aware_utc(checkpoint.last_attempt_at, "last_attempt_at")
        delay = next_delay_seconds(
            policy,
            PollState(last_attempt=attempted, consecutive_failures=checkpoint.consecutive_failures),
        )
        from datetime import timedelta
        due_at = attempted + timedelta(seconds=delay)

    lifecycle = PollLifecycle.DUE if current >= due_at else PollLifecycle.WAITING
    return PollPlan(checkpoint.target_id, lifecycle, due_at, checkpoint.cursor, key)
