#!/usr/bin/env python3
"""Offline, deterministic current-disposition evaluator for FSA subjects.

Consumes captured, revision-bound evidence. It does not collect provider state,
authorize operations, or mutate repositories, branches, PRs/MRs, or workflows.
"""
from __future__ import annotations

from datetime import datetime, timezone
import json
import sys
from typing import Any, Mapping

ENGINE_ID = "agnostic-current-disposition-engine"
ENGINE_VERSION = "0.1.0"
STATUSES = {"pass", "fail", "blocked", "pending", "stale", "unknown", "not_applicable"}
DIMENSIONS = {"lifecycle", "validation", "review", "policy", "synchronization"}
PRECEDENCE = ("fail", "blocked", "stale", "pending", "unknown")


class DispositionContractError(ValueError):
    """Raised when a disposition snapshot is malformed or ambiguous."""


def _timestamp(value: Any, field: str) -> datetime:
    if not isinstance(value, str) or not value.strip():
        raise DispositionContractError(f"{field} must be a non-empty ISO-8601 timestamp")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise DispositionContractError(f"{field} must be valid ISO-8601") from exc
    if parsed.tzinfo is None:
        raise DispositionContractError(f"{field} must include a timezone")
    return parsed.astimezone(timezone.utc)


def _nonempty(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


def evaluate(snapshot: Mapping[str, Any], *, evaluated_at: str,
             max_age_seconds: int = 3600) -> dict[str, Any]:
    """Evaluate a normalized evidence snapshot for one exact subject revision."""
    if not isinstance(snapshot, Mapping):
        raise DispositionContractError("snapshot must be an object")
    if snapshot.get("schema_version") != "1.0.0":
        raise DispositionContractError("unsupported schema_version")
    subject = snapshot.get("subject")
    if not isinstance(subject, Mapping):
        raise DispositionContractError("subject must be an object")
    for key in ("kind", "id", "revision"):
        if not _nonempty(subject.get(key)):
            raise DispositionContractError(f"subject.{key} must be a non-empty string")
    if not isinstance(max_age_seconds, int) or isinstance(max_age_seconds, bool) or max_age_seconds < 0:
        raise DispositionContractError("max_age_seconds must be a non-negative integer")
    now = _timestamp(evaluated_at, "evaluated_at")
    observed_at = _timestamp(snapshot.get("observed_at"), "observed_at")

    required = snapshot.get("required_dimensions")
    if not isinstance(required, list) or not required or any(x not in DIMENSIONS for x in required):
        raise DispositionContractError("required_dimensions must be a non-empty list of known dimensions")
    if len(set(required)) != len(required):
        raise DispositionContractError("required_dimensions must not contain duplicates")
    records = snapshot.get("dimensions")
    if not isinstance(records, Mapping):
        raise DispositionContractError("dimensions must be an object")
    unknown_keys = set(records) - DIMENSIONS
    if unknown_keys:
        raise DispositionContractError("unsupported dimensions: " + ", ".join(sorted(unknown_keys)))

    snapshot_age = (now - observed_at).total_seconds()
    snapshot_fresh = 0 <= snapshot_age <= max_age_seconds
    revision = subject["revision"]
    evaluated: dict[str, dict[str, Any]] = {}
    for dimension in required:
        record = records.get(dimension)
        if not isinstance(record, Mapping):
            evaluated[dimension] = {"status": "unknown", "reason": "dimension_evidence_missing", "evidence": []}
            continue
        status = record.get("status")
        evidence = record.get("evidence", [])
        if status not in STATUSES:
            status, reason = "unknown", "unrecognized_dimension_status"
        elif not isinstance(evidence, list) or any(not _nonempty(item) for item in evidence):
            status, reason = "unknown", "invalid_evidence_references"
        elif record.get("revision") != revision:
            status, reason = "unknown", "revision_mismatch"
        elif not snapshot_fresh:
            status, reason = "stale", "snapshot_stale_or_future_dated"
        elif not 0 <= (now - _timestamp(record.get("observed_at"), f"{dimension}.observed_at")).total_seconds() <= max_age_seconds:
            status, reason = "stale", "dimension_evidence_stale_or_future_dated"
        elif status == "pass" and not evidence:
            status, reason = "unknown", "passing_status_without_evidence"
        else:
            reason = record.get("reason", "")
            if not isinstance(reason, str):
                status, reason = "unknown", "invalid_reason"
        evaluated[dimension] = {
            "status": status,
            "reason": reason,
            "observed_at": record.get("observed_at"),
            "evidence": sorted(set(evidence)) if isinstance(evidence, list) and all(_nonempty(x) for x in evidence) else [],
        }

    statuses = [item["status"] for item in evaluated.values()]
    disposition = next((status for status in PRECEDENCE if status in statuses), "current")
    if not snapshot_fresh and disposition == "current":
        disposition = "stale"
    reasons = sorted({item["reason"] for item in evaluated.values() if item["reason"]})
    if not snapshot_fresh:
        reasons.append("snapshot_stale_or_future_dated")
        reasons = sorted(set(reasons))

    return {
        "engine_id": ENGINE_ID,
        "engine_version": ENGINE_VERSION,
        "subject": dict(subject),
        "observed_at": snapshot["observed_at"],
        "evaluated_at": evaluated_at,
        "current_disposition": disposition,
        "dimensions": evaluated,
        "reasons": reasons,
        "evidence_fresh": snapshot_fresh,
        "authorization": "not_evaluated",
        "mutation_performed": False,
        "provider_state_changed": False,
    }


def main() -> int:
    try:
        payload = json.load(sys.stdin)
        result = evaluate(payload["snapshot"], evaluated_at=payload["evaluated_at"],
                          max_age_seconds=payload.get("max_age_seconds", 3600))
        print(json.dumps(result, sort_keys=True, separators=(",", ":")))
        return 0
    except (KeyError, TypeError, ValueError, json.JSONDecodeError) as exc:
        print(json.dumps({"error": str(exc)}, sort_keys=True), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
