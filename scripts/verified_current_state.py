#!/usr/bin/env python3
"""Deterministic, offline evaluator for verified current-state snapshots.

This module consumes normalized evidence supplied by a caller. It performs no
network access, credential loading, provider mutation, or wall-clock lookup.
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping

STATES = {
    "verified_current", "verified_drift", "stale", "partial",
    "inconclusive", "unknown", "inaccessible", "unsupported",
    "conflicting", "not_observed",
}


def canonical(value: Any) -> str:
    """Stable JSON representation used only for equality comparisons."""
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def parse_time(value: Any) -> datetime | None:
    if not isinstance(value, str) or not value.strip():
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        return None
    return parsed.astimezone(timezone.utc)


def _result(state: str, reasons: list[str], request: Mapping[str, Any],
            observation: Mapping[str, Any] | None, evaluated_at: str) -> dict[str, Any]:
    resource = request.get("resource", {})
    obs = observation or {}
    return {
        "schema_version": "1.0",
        "resource": dict(resource) if isinstance(resource, Mapping) else {},
        "evaluated_at": evaluated_at,
        "result": state,
        "expected_state": request.get("expected_state"),
        "observed_state": obs.get("observed_state"),
        "last_verified_state": request.get("last_verified_state"),
        "observation": {
            "observed_at": obs.get("observed_at"),
            "source_revision": obs.get("source_revision"),
            "evidence_refs": list(obs.get("evidence_refs", []))
            if isinstance(obs.get("evidence_refs", []), list) else [],
        },
        "coverage": {
            "complete": obs.get("coverage_complete") is True,
            "scope": obs.get("coverage_scope", "unspecified"),
        },
        "reasons": reasons,
        "limitations": list(obs.get("limitations", []))
        if isinstance(obs.get("limitations", []), list) else [],
    }


def evaluate(request: Mapping[str, Any], observation: Mapping[str, Any] | None,
             policy: Mapping[str, Any], evaluated_at: str) -> dict[str, Any]:
    """Classify one scoped observation; identical inputs yield identical output."""
    if not isinstance(request, Mapping) or not isinstance(policy, Mapping):
        raise ValueError("request and policy must be objects")
    resource = request.get("resource")
    if not isinstance(resource, Mapping) or not all(
        isinstance(resource.get(k), str) and resource[k].strip()
        for k in ("provider", "resource_type", "resource_id", "scope")
    ):
        raise ValueError("resource requires provider, resource_type, resource_id, and scope")
    now = parse_time(evaluated_at)
    if now is None:
        raise ValueError("evaluated_at must be a timezone-aware timestamp")
    max_age = policy.get("max_age_seconds")
    if not isinstance(max_age, int) or isinstance(max_age, bool) or max_age < 0:
        raise ValueError("policy.max_age_seconds must be a non-negative integer")

    if observation is None:
        return _result("not_observed", ["NO_OBSERVATION"], request, None, evaluated_at)
    if not isinstance(observation, Mapping):
        raise ValueError("observation must be an object or null")

    if observation.get("supported") is False:
        return _result("unsupported", ["RESOURCE_OR_CHECK_UNSUPPORTED"], request, observation, evaluated_at)
    if observation.get("accessible") is False:
        return _result("inaccessible", ["AUTHORITATIVE_READ_INACCESSIBLE"], request, observation, evaluated_at)
    if observation.get("conflicting") is True:
        return _result("conflicting", ["CONTRADICTORY_AUTHORITATIVE_OBSERVATIONS"], request, observation, evaluated_at)

    observed_at = parse_time(observation.get("observed_at"))
    if observed_at is None:
        return _result("unknown", ["OBSERVATION_TIMESTAMP_MISSING_OR_INVALID"], request, observation, evaluated_at)
    age = (now - observed_at).total_seconds()
    if age < 0:
        return _result("inconclusive", ["OBSERVATION_TIME_IN_FUTURE"], request, observation, evaluated_at)
    if age > max_age:
        return _result("stale", ["OBSERVATION_EXCEEDS_FRESHNESS_POLICY"], request, observation, evaluated_at)
    if observation.get("coverage_complete") is not True:
        return _result("partial", ["OBSERVATION_COVERAGE_INCOMPLETE"], request, observation, evaluated_at)

    expected = request.get("expected_state")
    observed = observation.get("observed_state")
    evidence_refs = observation.get("evidence_refs")
    if not isinstance(expected, Mapping) or not isinstance(observed, Mapping):
        return _result("inconclusive", ["EXPECTED_OR_OBSERVED_STATE_MISSING"], request, observation, evaluated_at)
    if observation.get("exact_revision_match") is not True:
        return _result("inconclusive", ["EXPECTED_REVISION_NOT_VERIFIED"], request, observation, evaluated_at)
    if not isinstance(evidence_refs, list) or not evidence_refs or any(
        not isinstance(ref, str) or not ref.strip() for ref in evidence_refs
    ):
        return _result("inconclusive", ["VERIFIABLE_EVIDENCE_REFERENCE_MISSING"], request, observation, evaluated_at)

    if canonical(expected) != canonical(observed):
        return _result("verified_drift", ["OBSERVED_STATE_DIFFERS_FROM_EXPECTED"], request, observation, evaluated_at)

    checks = observation.get("postconditions")
    if not isinstance(checks, list) or not checks:
        return _result("inconclusive", ["INDEPENDENT_POSTCONDITIONS_MISSING"], request, observation, evaluated_at)
    for check in checks:
        if not isinstance(check, Mapping):
            return _result("inconclusive", ["POSTCONDITION_MALFORMED"], request, observation, evaluated_at)
        if check.get("satisfied") is not True or check.get("independently_verified") is not True:
            return _result("inconclusive", ["POSTCONDITION_NOT_INDEPENDENTLY_VERIFIED"], request, observation, evaluated_at)
        if not isinstance(check.get("evidence_ref"), str) or not check["evidence_ref"].strip():
            return _result("inconclusive", ["POSTCONDITION_EVIDENCE_MISSING"], request, observation, evaluated_at)

    return _result("verified_current", ["EXPECTED_STATE_MATCHES_INDEPENDENTLY_VERIFIED_OBSERVATION"],
                   request, observation, evaluated_at)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", help="JSON object with request, observation, policy, and evaluated_at")
    args = parser.parse_args()
    try:
        payload = json.loads(Path(args.input).read_text(encoding="utf-8"))
        if not isinstance(payload, dict):
            raise ValueError("input must be a JSON object")
        output = evaluate(payload.get("request"), payload.get("observation"),
                          payload.get("policy", {}), payload.get("evaluated_at"))
        sys.stdout.write(json.dumps(output, indent=2, sort_keys=True) + "\n")
    except (OSError, json.JSONDecodeError, ValueError) as exc:
        print(f"verified-current-state: rejected: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
