"""Provider-neutral, side-effect-free polling policy primitives for FSA.

This module plans polling; it does not perform network or filesystem I/O.
Adapters must enforce authorization and provide their own bounded fetchers.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import math
from typing import Optional


@dataclass(frozen=True)
class PollPolicy:
    interval_seconds: int = 300
    minimum_seconds: int = 30
    maximum_seconds: int = 3600
    max_failures: int = 8
    backoff_factor: float = 2.0

    def validate(self) -> None:
        if self.minimum_seconds < 1:
            raise ValueError("minimum_seconds must be positive")
        if self.maximum_seconds < self.minimum_seconds:
            raise ValueError("maximum_seconds must be >= minimum_seconds")
        if not self.minimum_seconds <= self.interval_seconds <= self.maximum_seconds:
            raise ValueError("interval_seconds must be within configured bounds")
        if self.max_failures < 0 or self.backoff_factor < 1:
            raise ValueError("invalid retry policy")


@dataclass(frozen=True)
class PollState:
    last_attempt: Optional[datetime] = None
    consecutive_failures: int = 0
    paused: bool = False


def next_delay_seconds(policy: PollPolicy, state: PollState) -> int:
    """Return a deterministic bounded delay; paused sources return zero."""
    policy.validate()
    if state.paused:
        return 0
    failures = max(0, state.consecutive_failures)
    if failures >= policy.max_failures and policy.max_failures > 0:
        return policy.maximum_seconds
    if policy.interval_seconds >= policy.maximum_seconds or policy.backoff_factor == 1:
        return min(policy.maximum_seconds, max(policy.minimum_seconds, policy.interval_seconds))
    saturation = math.log(
        policy.maximum_seconds / policy.interval_seconds
    ) / math.log(policy.backoff_factor)
    if failures >= math.ceil(saturation):
        return policy.maximum_seconds
    delay = policy.interval_seconds * (policy.backoff_factor ** failures)
    return min(policy.maximum_seconds, max(policy.minimum_seconds, int(delay)))


def next_poll_at(policy: PollPolicy, state: PollState) -> Optional[datetime]:
    """Return an aware UTC deadline, or None when paused/never scheduled."""
    if state.paused:
        return None
    if state.last_attempt is None:
        return datetime.now(timezone.utc)
    attempted = state.last_attempt
    if attempted.tzinfo is None:
        raise ValueError("last_attempt must be timezone-aware")
    return attempted.astimezone(timezone.utc) + timedelta(
        seconds=next_delay_seconds(policy, state)
    )


def is_due(policy: PollPolicy, state: PollState, now: datetime) -> bool:
    """Check due state against the caller's clock, including first poll."""
    policy.validate()
    if now.tzinfo is None:
        raise ValueError("now must be timezone-aware")
    if state.paused:
        return False
    # An unscheduled source is immediately due. Avoid comparing against a
    # separately sampled wall clock in next_poll_at(), which creates a race.
    if state.last_attempt is None:
        return True
    deadline = next_poll_at(policy, state)
    return deadline is not None and now.astimezone(timezone.utc) >= deadline
