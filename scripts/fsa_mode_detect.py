#!/usr/bin/env python3
"""Offline evidence-based FSA mode and node-role classifier.

The caller supplies observations; this module performs no provider calls and
never infers autonomous mode from absent credentials, failed lookups or names.
"""
from __future__ import annotations

import argparse
from datetime import datetime
import json
import sys
from typing import Any

VALID_MODES = {"managed", "autonomous"}
VALID_ROLES = {"source", "managed_consumer", "mirror", "downstream_fork", "autonomous_repository"}


def _time(value: Any) -> datetime | None:
    if not isinstance(value, str):
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if parsed.tzinfo is None:
            return None
        return parsed
    except ValueError:
        return None


def detect(request: dict[str, Any]) -> dict[str, Any]:
    """Classify only from verified, currently valid evidence."""
    if not isinstance(request, dict):
        return {"mode": "unknown", "node_role": "unknown", "classification": "unknown",
                "reason_codes": ["INVALID_REQUEST"]}
    evaluated_at = _time(request.get("evaluation_time"))
    if evaluated_at is None:
        return {"mode": "unknown", "node_role": "unknown", "classification": "unknown",
                "reason_codes": ["EVALUATION_TIME_MISSING_OR_INVALID"]}

    valid: dict[str, set[str]] = {"mode": set(), "role": set()}
    stale = False
    rejected = False
    evidence = request.get("evidence", [])
    if not isinstance(evidence, list):
        evidence = []
        rejected = True

    for item in evidence:
        if not isinstance(item, dict) or item.get("trust") != "verified":
            rejected = True
            continue
        observed = _time(item.get("observed_at"))
        expires = _time(item.get("expires_at"))
        if (observed is None or expires is None or observed > evaluated_at
                or expires < evaluated_at or expires < observed):
            stale = True
            continue
        kind, value = item.get("kind"), item.get("result")
        if kind == "managed_state" and isinstance(value, str) and value in VALID_MODES:
            valid["mode"].add(value)
        elif kind == "node_role" and isinstance(value, str) and value in VALID_ROLES:
            valid["role"].add(value)
        else:
            rejected = True

    conflicts = [name for name, values in valid.items() if len(values) > 1]
    if conflicts:
        classification = "conflicting"
    elif len(valid["mode"]) == 1 and len(valid["role"]) == 1:
        classification = "verified"
    elif stale:
        classification = "stale"
    else:
        classification = "unknown"

    reasons = []
    if conflicts:
        reasons.append("CONFLICTING_" + "_AND_".join(name.upper() for name in conflicts))
    if stale:
        reasons.append("STALE_OR_UNDATED_EVIDENCE")
    if rejected:
        reasons.append("UNTRUSTED_OR_UNRECOGNIZED_EVIDENCE")
    if not valid["mode"]:
        reasons.append("MODE_NOT_ESTABLISHED")
    if not valid["role"]:
        reasons.append("NODE_ROLE_NOT_ESTABLISHED")

    return {
        "mode": next(iter(valid["mode"])) if len(valid["mode"]) == 1 else "unknown",
        "node_role": next(iter(valid["role"])) if len(valid["role"]) == 1 else "unknown",
        "classification": classification,
        "reason_codes": reasons or ["VERIFIED_EVIDENCE"],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("request", nargs="?", default="-", help="JSON file, or - for stdin")
    args = parser.parse_args()
    try:
        raw = sys.stdin.read() if args.request == "-" else open(args.request, encoding="utf-8").read()
        result = detect(json.loads(raw))
    except (OSError, json.JSONDecodeError) as exc:
        print(json.dumps({"mode": "unknown", "node_role": "unknown", "classification": "unknown",
                          "reason_codes": ["INVALID_INPUT"]}, sort_keys=True))
        print(f"fsa-mode-detect: {exc}", file=sys.stderr)
        return 2
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
