#!/usr/bin/env python3
"""Provider-neutral, read-only required-CI evaluator.

The caller discovers policy and fetches records. Every record MUST carry the
commit SHA to which it belongs. Incomplete retrieval or unavailable policy
cannot produce a green result. This module performs no network or mutation.
"""
from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timezone
from typing import Any, Iterable


TERMINAL_FAILURES = {
    "failure": "failed",
    "action_required": "failed",
    "timed_out": "timed_out",
    "cancelled": "cancelled",
}
PENDING_STATES = {"queued", "requested", "waiting", "pending", "in_progress"}


def _state(record: dict[str, Any]) -> str:
    """Normalize a GitHub check-run or legacy commit-status record."""
    source = record.get("source")
    if source == "check_run":
        status = str(record.get("status", "")).lower()
        conclusion = str(record.get("conclusion") or "").lower()
        if status != "completed":
            return "pending" if status in PENDING_STATES else "inconclusive"
        if conclusion == "success":
            return "passed"
        if conclusion in TERMINAL_FAILURES:
            return TERMINAL_FAILURES[conclusion]
        if conclusion == "skipped":
            return "skipped"
        return "inconclusive"

    if source == "status":
        state = str(record.get("state", "")).lower()
        if state == "success":
            return "passed"
        if state in {"failure", "error"}:
            return "failed"
        if state == "pending":
            return "pending"
    return "inconclusive"


def evaluate_required_checks(
    expected_sha: str,
    required_checks: Iterable[str],
    records: Iterable[dict[str, Any]],
    *,
    policy_version: str = "1",
    evaluated_at: str | None = None,
    policy_available: bool = True,
    evidence_complete: bool = True,
    pagination_complete: bool = True,
    retrieval_errors: Iterable[str] = (),
) -> dict[str, Any]:
    """Evaluate exact-head checks, failing closed on incomplete evidence.

    policy_available must be false when required-check policy could not be read.
    evidence_complete and pagination_complete must reflect verified retrieval.
    Retrieval errors are diagnostic only; they never override a failed check.
    """
    if not isinstance(expected_sha, str) or not expected_sha.strip():
        raise ValueError("expected_sha must be a non-empty commit SHA")

    required = sorted({str(name).strip() for name in required_checks if str(name).strip()})
    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    stale_names: set[str] = set()
    for record in records:
        if not isinstance(record, dict):
            continue
        name = str(record.get("name") or record.get("context") or "").strip()
        if name not in required:
            continue
        record_sha = record.get("head_sha") if record.get("source") == "check_run" else record.get("sha")
        if not record_sha:
            grouped[name].append({"state": "inconclusive", "reason": "missing_sha"})
        elif record_sha != expected_sha:
            stale_names.add(name)
        else:
            grouped[name].append({"state": _state(record), "reason": "exact_sha"})

    checks = []
    for name in required:
        matches = grouped.get(name, [])
        if len(matches) > 1:
            state, reason = "ambiguous", "multiple_matching_records"
        elif len(matches) == 1:
            state, reason = matches[0]["state"], matches[0]["reason"]
        elif name in stale_names:
            state, reason = "stale", "only_records_for_other_sha"
        else:
            state, reason = "missing", "no_matching_record"
        checks.append({"name": name, "state": state, "reason": reason})

    states = [item["state"] for item in checks]
    # An observed failure remains a failure even if other retrieval is partial.
    # Incomplete policy/evidence can never produce a green result.
    if any(state in {"failed", "cancelled", "timed_out"} for state in states):
        overall = "failed"
    elif not required or not policy_available or not evidence_complete or not pagination_complete:
        overall = "inconclusive"
    elif all(state == "passed" for state in states):
        overall = "passed"
    elif any(state == "pending" for state in states):
        overall = "pending"
    else:
        overall = "inconclusive"

    errors = [str(error) for error in retrieval_errors if str(error).strip()]
    limitations = [
        "Required-check policy discovery is supplied by the caller.",
        "A pass proves only that the listed checks passed for expected_sha.",
        "This result is not merge authorization or a code-quality/security verdict.",
    ]
    if not policy_available:
        limitations.append("Required-check policy was unavailable or could not be authenticated.")
    if not evidence_complete:
        limitations.append("Provider evidence retrieval was incomplete.")
    if not pagination_complete:
        limitations.append("Pagination completion was not established.")
    if errors:
        limitations.append("One or more provider retrieval errors were reported.")

    return {
        "schema_version": "1",
        "policy_version": str(policy_version),
        "expected_sha": expected_sha,
        "evaluated_at": evaluated_at or datetime.now(timezone.utc).isoformat(),
        "overall": overall,
        "policy_available": bool(policy_available),
        "evidence_complete": bool(evidence_complete),
        "pagination_complete": bool(pagination_complete),
        "retrieval_errors": errors,
        "required_count": len(required),
        "passed_count": sum(state == "passed" for state in states),
        "checks": checks,
        "limitations": limitations,
    }
