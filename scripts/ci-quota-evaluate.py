#!/usr/bin/env python3
"""Evaluate normalized CI resource observations without provider I/O or mutation.

The evaluator intentionally does not fetch, normalize provider payloads, infer
missing balances, or schedule work. Adapters/upstream normalizers supply
observations; this script evaluates explicit requirements against them.
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping


CONFIDENCE = {"unknown": 0, "low": 1, "medium": 2, "high": 3}
VALID_STATUSES = {"available", "constrained", "exhausted", "unknown", "unsupported", "error"}


class EvaluationError(ValueError):
    """Input contract is malformed."""


def parse_time(value: Any, field: str) -> datetime:
    if not isinstance(value, str) or not value.strip():
        raise EvaluationError(f"{field} must be an ISO-8601 timestamp")
    text = value.strip()
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError as exc:
        raise EvaluationError(f"{field} must be an ISO-8601 timestamp") from exc
    if parsed.tzinfo is None:
        raise EvaluationError(f"{field} must include a timezone")
    return parsed.astimezone(timezone.utc)


def validate_observation(item: Mapping[str, Any]) -> None:
    required = ("observation_id", "provider", "resource", "scope", "unit",
                "observed_at", "confidence", "source", "status")
    missing = [key for key in required if key not in item]
    if missing:
        raise EvaluationError("observation missing required fields: " + ", ".join(missing))
    if item.get("schema_version") != "1.0":
        raise EvaluationError("observation schema_version must be '1.0'")
    if not isinstance(item["resource"], dict) or not item["resource"].get("class") or not item["resource"].get("name"):
        raise EvaluationError("observation resource must include class and name")
    if not isinstance(item["scope"], dict) or not item["scope"].get("type") or not item["scope"].get("id"):
        raise EvaluationError("observation scope must include type and id")
    if item["confidence"] not in CONFIDENCE:
        raise EvaluationError("observation confidence is invalid")
    if item["status"] not in VALID_STATUSES:
        raise EvaluationError("observation status is invalid")
    parse_time(item["observed_at"], "observed_at")
    if item.get("fresh_until") is not None:
        parse_time(item["fresh_until"], "fresh_until")
    for key in ("limit", "used", "remaining"):
        value = item.get(key)
        if value is not None and (isinstance(value, bool) or not isinstance(value, (int, float)) or value < 0):
            raise EvaluationError(f"observation {key} must be a non-negative number or null")


def evaluate(request: Mapping[str, Any], now: datetime) -> dict[str, Any]:
    observations = request.get("observations")
    requirements = request.get("requirements")
    if not isinstance(observations, list) or not isinstance(requirements, list) or not requirements:
        raise EvaluationError("input requires observations[] and a non-empty requirements[]")
    by_id: dict[str, Mapping[str, Any]] = {}
    for item in observations:
        if not isinstance(item, dict):
            raise EvaluationError("each observation must be an object")
        validate_observation(item)
        key = item["observation_id"]
        if key in by_id:
            raise EvaluationError(f"duplicate observation_id: {key}")
        by_id[key] = item

    decisions = []
    for requirement in requirements:
        if not isinstance(requirement, dict):
            raise EvaluationError("each requirement must be an object")
        required_fields = ("resource_class", "resource_name", "scope_type", "scope_id", "unit")
        if any(not requirement.get(key) for key in required_fields):
            raise EvaluationError("requirement must identify resource, scope and unit")
        match = next((o for o in by_id.values()
                      if o["resource"]["class"] == requirement["resource_class"]
                      and o["resource"]["name"] == requirement["resource_name"]
                      and o["scope"]["type"] == requirement["scope_type"]
                      and o["scope"]["id"] == requirement["scope_id"]
                      and o["unit"] == requirement["unit"]), None)
        if match is None:
            decisions.append({"resource_name": requirement["resource_name"], "status": "unknown",
                              "reason": "no observation matches resource, scope and unit"})
            continue

        observed_at = parse_time(match["observed_at"], "observed_at")
        minimum_confidence = requirement.get("minimum_confidence", "low")
        if minimum_confidence not in CONFIDENCE:
            raise EvaluationError("minimum_confidence must be unknown, low, medium or high")
        max_age = requirement.get("max_age_seconds", 900)
        if isinstance(max_age, bool) or not isinstance(max_age, int) or max_age < 0:
            raise EvaluationError("max_age_seconds must be a non-negative integer")
        fresh_until = parse_time(match["fresh_until"], "fresh_until") if match.get("fresh_until") else None
        if observed_at > now or (now - observed_at).total_seconds() > max_age or (fresh_until and now > fresh_until):
            status, reason = "stale", "observation is outside its freshness policy"
        elif match["status"] in {"unknown", "unsupported", "error"}:
            status, reason = "unknown", match.get("reason") or f"observation status is {match['status']}"
        elif match["status"] == "exhausted":
            status, reason = "unavailable", match.get("reason") or "resource is exhausted"
        elif match["status"] == "constrained":
            status, reason = "constrained", match.get("reason") or "provider reports constrained capacity"
        elif match["remaining"] is None:
            status, reason = "unknown", "remaining value is not reported; evaluator will not infer it"
        else:
            minimum = requirement.get("minimum_remaining", 0)
            warning = requirement.get("warning_remaining")
            if isinstance(minimum, bool) or not isinstance(minimum, (int, float)) or minimum < 0:
                raise EvaluationError("minimum_remaining must be a non-negative number")
            if warning is not None and (isinstance(warning, bool) or not isinstance(warning, (int, float)) or warning < minimum):
                raise EvaluationError("warning_remaining must be a number greater than or equal to minimum_remaining")
            if match["remaining"] < minimum:
                status, reason = "unavailable", "remaining capacity is below the required minimum"
            elif warning is not None and match["remaining"] < warning:
                status, reason = "constrained", "remaining capacity is below the warning threshold"
            elif CONFIDENCE[match["confidence"]] < CONFIDENCE[minimum_confidence]:
                status, reason = "constrained", "observation confidence is below the required confidence"
            else:
                status, reason = "ready", "fresh observation satisfies the declared requirement"

        decisions.append({
            "resource_name": requirement["resource_name"],
            "observation_id": match["observation_id"],
            "status": status,
            "reason": reason,
            "provider": match["provider"],
            "scope": match["scope"],
            "unit": match["unit"],
            "remaining": match["remaining"],
            "observed_at": match["observed_at"],
            "confidence": match["confidence"],
            "evidence_ref": match.get("evidence_ref"),
        })

    statuses = {item["status"] for item in decisions}
    if "stale" in statuses:
        aggregate = "stale"
    elif "unknown" in statuses:
        aggregate = "unknown"
    elif "unavailable" in statuses:
        aggregate = "unavailable"
    elif "constrained" in statuses:
        aggregate = "constrained"
    else:
        aggregate = "ready"
    return {
        "schema_version": "1.0",
        "engine": "agnostic-ci-quota",
        "mode": "offline-read-only",
        "status": aggregate,
        "requirements_evaluated": len(decisions),
        "decisions": decisions,
        "authorization": "not-evaluated",
        "dispatch_authorized": False,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path, help="JSON request containing observations and requirements")
    parser.add_argument("--now", help="fixed ISO-8601 evaluation time for reproducible tests")
    args = parser.parse_args(argv)
    try:
        request = json.loads(args.input.read_text(encoding="utf-8"))
        if not isinstance(request, dict):
            raise EvaluationError("input must be a JSON object")
        now = parse_time(args.now, "--now") if args.now else datetime.now(timezone.utc)
        result = evaluate(request, now)
    except (OSError, json.JSONDecodeError, EvaluationError) as exc:
        print(json.dumps({"error": str(exc)}), file=sys.stderr)
        return 2
    print(json.dumps(result, sort_keys=True, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
