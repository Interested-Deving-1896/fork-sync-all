#!/usr/bin/env python3
"""Provider-neutral, read-only required-CI evaluator.

The caller is responsible for discovering the required-check policy and fetching
records. Every record MUST carry the commit SHA to which it belongs. This module
never calls a provider API, dispatches workflows, reruns jobs, or authorizes merges.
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
PENDING_STATES = {
    "queued", "requested", "waiting", "pending", "in_progress",
}
VALID_STATES = {
    "passed", "failed", "pending", "skipped", "cancelled", "timed_out",
    "missing", "stale", "unavailable", "inconclusive", "ambiguous",
}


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
        if conclusion in {"skipped", "neutral"}:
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
) -> dict[str, Any]:
    """Evaluate exact-head required checks; unknown evidence never passes.

    Input record shape:
      check run: {"source":"check_run","name":"build","head_sha":"... ",
                  "status":"completed","conclusion":"success"}
      status:    {"source":"status","name":"lint","sha":"...","state":"success"}

    Required names are matched exactly and case-sensitively. Records without a
    SHA, records for another SHA, duplicate matches, and unknown states cannot
    produce a pass. The result is deterministic apart from evaluated_at.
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

    results = []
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
        results.append({"name": name, "state": state, "reason": reason})

    states = [item["state"] for item in results]
    if not required:
        overall = "inconclusive"
    elif all(state == "passed" for state in states):
        overall = "passed"
    elif any(state in {"failed", "cancelled", "timed_out"} for state in states):
        overall = "failed"
    elif any(state in {"pending"} for state in states):
        overall = "pending"
    else:
        overall = "inconclusive"

    return {
        "schema_version": "1",
        "policy_version": str(policy_version),
        "expected_sha": expected_sha,
        "evaluated_at": evaluated_at or datetime.now(timezone.utc).isoformat(),
        "overall": overall,
        "required_count": len(required),
        "passed_count": sum(state == "passed" for state in states),
        "checks": results,
        "limitations": [
            "Required-check policy discovery is supplied by the caller.",
            "A pass proves only that the listed checks passed for expected_sha.",
            "This result is not merge authorization or a code-quality/security verdict.",
        ],
    }
