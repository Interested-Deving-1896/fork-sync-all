#!/usr/bin/env python3
"""Convert the read-only GitLab group usage snapshot to PRQIME observations.

Project-level rows are attribution only. The only quota observation emitted
uses the namespace-level ciMinutesUsage total and the namespace shared-runner
limit; this module never treats project usage as an independent quota.
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path
from typing import Any


def optional_number(value: Any, field: str) -> float | int | None:
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{field} must be a number or null")
    if not math.isfinite(value) or value < 0:
        raise ValueError(f"{field} must be a finite non-negative number or null")
    return value


def convert(snapshot: Any) -> dict[str, Any]:
    if not isinstance(snapshot, dict):
        raise ValueError("snapshot must be a JSON object")
    if snapshot.get("schema_version") != 1:
        raise ValueError("unsupported or missing schema_version")
    if snapshot.get("platform") != "gitlab":
        raise ValueError("platform must be gitlab")
    if snapshot.get("resource") != "ci_compute_minutes":
        raise ValueError("resource must be ci_compute_minutes")
    namespace = snapshot.get("namespace")
    group_id = snapshot.get("namespace_id")
    observed_at = snapshot.get("observed_at")
    if not isinstance(namespace, str) or not namespace.strip():
        raise ValueError("namespace must be a non-empty string")
    if not isinstance(group_id, str) or not group_id.strip():
        raise ValueError("namespace_id must be a non-empty string")
    if not isinstance(observed_at, str) or not observed_at.strip():
        raise ValueError("observed_at must be a non-empty timestamp string")
    if snapshot.get("unit") != "minutes" or snapshot.get("window") != "monthly":
        raise ValueError("GitLab CI compute-minute snapshot must use minutes/monthly")

    attribution = snapshot.get("project_attribution")
    if not isinstance(attribution, dict):
        raise ValueError("project_attribution metadata is required")
    if attribution.get("is_namespace_quota") is not False:
        raise ValueError("project attribution must not be represented as namespace quota")

    limit = optional_number(snapshot.get("limit"), "limit")
    used = optional_number(snapshot.get("used"), "used")
    remaining = optional_number(snapshot.get("remaining"), "remaining")
    if limit is not None and limit <= 0:
        raise ValueError("limit must be positive when known")
    if limit is not None and used is not None:
        expected_remaining = max(limit - used, 0)
        if remaining is None or not math.isclose(float(remaining), float(expected_remaining), abs_tol=1e-9):
            raise ValueError("remaining does not match namespace limit and used values")
    elif remaining is not None:
        raise ValueError("remaining must be null when namespace limit or usage is unknown")

    observation = {
        "kind": "quota",
        "platform": "gitlab",
        "namespace": namespace,
        "project": None,
        "resource": "ci_compute_minutes",
        "limit": limit,
        "used": used,
        "remaining": remaining,
        "unit": "minutes",
        "window": "monthly",
        "reset_at": None,
        "observed_at": observed_at,
        "source_reference": snapshot.get("source_reference"),
        "provider_native_id": group_id,
        "confidence": snapshot.get("confidence", "unknown"),
    }
    return {"observations": [observation]}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", required=True, help="GitLab ci-quota-usage.json snapshot")
    args = parser.parse_args()
    try:
        snapshot = json.loads(Path(args.input).read_text(encoding="utf-8"))
        result = convert(snapshot)
    except (OSError, json.JSONDecodeError, ValueError) as exc:
        print(json.dumps({"ok": False, "error": str(exc)}), file=sys.stderr)
        return 2
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
