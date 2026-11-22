"""Provider-neutral classification and bounded HTTP policy for external services.

This module deliberately reports access restrictions as inconclusive rather than
claiming that a destination is dead. It does not attempt to bypass provider
controls, authentication, or bot protection.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from enum import StrEnum
from typing import Mapping


class Outcome(StrEnum):
    REACHABLE = "reachable"
    NOT_FOUND = "not_found"
    BLOCKED_OR_RESTRICTED = "blocked_or_restricted"
    RATE_LIMITED = "rate_limited"
    TRANSIENT_FAILURE = "transient_failure"
    INVALID_DESTINATION = "invalid_destination"
    INDETERMINATE = "indeterminate"


@dataclass(frozen=True)
class ServiceResult:
    outcome: Outcome
    status: int | None = None
    retryable: bool = False
    reason: str = ""


def classify_http_status(status: int) -> ServiceResult:
    """Classify an HTTP status without confusing access policy with link death."""
    if 200 <= status < 400:
        return ServiceResult(Outcome.REACHABLE, status, reason="successful response")
    if status in {404, 410}:
        return ServiceResult(Outcome.NOT_FOUND, status, reason="destination not found")
    if status in {401, 403, 407}:
        return ServiceResult(
            Outcome.BLOCKED_OR_RESTRICTED, status,
            reason="remote service restricted this request; destination validity is unknown",
        )
    if status == 429:
        return ServiceResult(
            Outcome.RATE_LIMITED, status, retryable=True,
            reason="remote service rate-limited this request",
        )
    if status in {408, 425, 500, 502, 503, 504}:
        return ServiceResult(
            Outcome.TRANSIENT_FAILURE, status, retryable=True,
            reason="temporary HTTP failure",
        )
    if 400 <= status < 500:
        return ServiceResult(Outcome.INDETERMINATE, status, reason="unclassified client response")
    if 500 <= status < 600:
        return ServiceResult(
            Outcome.TRANSIENT_FAILURE, status, retryable=True,
            reason="server-side failure",
        )
    return ServiceResult(Outcome.INDETERMINATE, status, reason="unexpected HTTP status")


def classify_transport_failure(reason: str = "") -> ServiceResult:
    return ServiceResult(
        Outcome.TRANSIENT_FAILURE, retryable=True,
        reason=reason or "transport failure",
    )


def retry_after_seconds(headers: Mapping[str, str] | None, now: datetime | None = None) -> float | None:
    """Parse Retry-After delta-seconds or HTTP-date; return None when absent/invalid."""
    if not headers:
        return None
    raw = next((v for k, v in headers.items() if k.casefold() == "retry-after"), None)
    if raw is None:
        return None
    try:
        return max(0.0, float(raw.strip()))
    except (TypeError, ValueError):
        pass
    try:
        target = parsedate_to_datetime(raw)
        if target.tzinfo is None:
            target = target.replace(tzinfo=timezone.utc)
        current = now or datetime.now(timezone.utc)
        if current.tzinfo is None:
            current = current.replace(tzinfo=timezone.utc)
        return max(0.0, (target - current).total_seconds())
    except (TypeError, ValueError, OverflowError):
        return None


def is_non_blocking_outcome(outcome: Outcome | str) -> bool:
    """Access restrictions and throttling are visible but not proof of a dead URL."""
    return Outcome(outcome) in {
        Outcome.BLOCKED_OR_RESTRICTED,
        Outcome.RATE_LIMITED,
        Outcome.INDETERMINATE,
    }
