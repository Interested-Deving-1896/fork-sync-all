#!/usr/bin/env python3
"""Translate captured forge-capacity snapshots into blocker observations.

This is an offline adapter: it never contacts a provider or runner. The
forge-capacity observer remains the source of runner facts; this module only
normalizes those facts into the Infrastructure Blocker Engine contract.
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping


def adapt_capacity_snapshot(
    snapshot: Mapping[str, Any],
    *,
    operation_id: str | None = None,
    max_age_seconds: int = 3600,
    as_of: datetime | None = None,
) -> dict[str, Any]:
    """Return a v1.0 blocker snapshot without upgrading uncertain evidence."""
    if not isinstance(snapshot, Mapping):
        raise ValueError("capacity snapshot must be an object")
    if isinstance(max_age_seconds, bool) or not isinstance(max_age_seconds, int) or max_age_seconds < 0:
        raise ValueError("max_age_seconds must be a non-negative integer")

    required = ("platform", "scope", "source", "observed_at", "total", "running", "queued", "confidence")
    missing = [key for key in required if key not in snapshot]
    if missing:
        raise ValueError(f"capacity snapshot missing required field(s): {', '.join(missing)}")

    def count(name: str, *, nullable: bool = False) -> int | None:
        value = snapshot[name]
        if nullable and value is None:
            return None
        if isinstance(value, bool) or not isinstance(value, int) or value < 0:
            raise ValueError(f"{name} must be a non-negative integer" + (" or null" if nullable else ""))
        return value

    total = count("total", nullable=True)
    running = count("running")
    queued = count("queued")
    observed_raw = snapshot["observed_at"]
    if not isinstance(observed_raw, str):
        raise ValueError("observed_at must be a timestamp string")
    try:
        observed = datetime.fromisoformat(observed_raw.replace("Z", "+00:00"))
        if observed.tzinfo is None:
            raise ValueError("observed_at must include a timezone")
        observed = observed.astimezone(timezone.utc)
    except ValueError as exc:
        raise ValueError("observed_at must be a valid timezone-aware timestamp") from exc

    now = as_of or datetime.now(timezone.utc)
    if now.tzinfo is None:
        raise ValueError("as_of must include a timezone")
    age = (now.astimezone(timezone.utc) - observed).total_seconds()
    confidence = snapshot["confidence"]
    failures = snapshot.get("repository_failures", 0)
    if isinstance(failures, bool) or not isinstance(failures, int) or failures < 0:
        raise ValueError("repository_failures must be a non-negative integer")

    complete = (
        confidence == "high"
        and failures == 0
        and total is not None
        and age >= 0
        and age <= max_age_seconds
    )
    if not complete:
        status = "unknown"
        completeness = "partial"
        reason = (
            f"Runner capacity evidence is not complete/fresh enough to classify "
            f"(confidence={confidence!r}, repository_failures={failures}, age_seconds={int(age)})."
        )
    elif running >= total:
        status = "blocked"
        completeness = "complete"
        reason = f"All observed runner capacity is in use ({running}/{total}); {queued} jobs are queued."
    elif queued > 0:
        status = "degraded"
        completeness = "complete"
        reason = f"Runner capacity remains ({total - running}/{total}) but {queued} jobs are queued."
    else:
        status = "clear"
        completeness = "complete"
        reason = f"Runner capacity is available ({total - running}/{total}) and no jobs are queued."

    platform = snapshot["platform"]
    source = snapshot["source"]
    scope = snapshot["scope"]
    if any(not isinstance(value, str) or not value.strip() for value in (platform, source, scope)):
        raise ValueError("platform, source, and scope must be non-empty strings")
    observation: dict[str, Any] = {
        "source": f"forge-capacity:{source}",
        "category": "runner_capacity",
        "status": status,
        "scope": f"{platform}:{scope}",
        "observed_at": observed.isoformat().replace("+00:00", "Z"),
        "completeness": completeness,
        "evidence_refs": [
            f"capacity-snapshot:{platform}:{scope}:{observed.isoformat()}"
        ],
        "reason": reason,
        "severity": "high" if status == "blocked" else "medium" if status == "degraded" else "unknown" if status == "unknown" else "low",
    }
    if operation_id is not None:
        if not isinstance(operation_id, str) or not operation_id.strip():
            raise ValueError("operation_id must be a non-empty string when supplied")
        observation["operation_id"] = operation_id

    return {
        "schema_version": "1.0",
        "inventory_completeness": "complete" if complete else "partial",
        "sources_scanned": [observation["source"]],
        "observations": [observation],
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("snapshot", type=Path, help="captured forge-capacity JSON snapshot")
    parser.add_argument("--operation-id")
    parser.add_argument("--as-of", help="ISO-8601 evaluation time (for reproducible tests)")
    parser.add_argument("--max-age-seconds", type=int, default=3600)
    args = parser.parse_args(argv)
    try:
        data = json.loads(args.snapshot.read_text(encoding="utf-8"))
        as_of = None
        if args.as_of:
            as_of = datetime.fromisoformat(args.as_of.replace("Z", "+00:00"))
        result = adapt_capacity_snapshot(
            data, operation_id=args.operation_id,
            max_age_seconds=args.max_age_seconds, as_of=as_of,
        )
    except (OSError, json.JSONDecodeError, ValueError) as exc:
        print(f"[infrastructure-blocker-adapter][error] {exc}", file=sys.stderr)
        return 2
    json.dump(result, sys.stdout, sort_keys=True, indent=2)
    sys.stdout.write("\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
