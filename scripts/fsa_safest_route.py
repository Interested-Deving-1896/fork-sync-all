#!/usr/bin/env python3
"""Deterministic, offline and advisory route selection for FSA operations.

This module never authorizes, dispatches, accesses providers, or mutates state.
A recommendation is not permission to execute. Missing or contradictory safety
facts produce HOLD rather than a permissive fallback.
"""
from __future__ import annotations

import argparse
import json
import sys
from typing import Any

BLOCKING_FLAGS = (
    "trusted", "evidence_fresh", "scope_verified", "credential_minimal",
    "reversible", "policy_compatible",
)


def select_route(request: dict[str, Any]) -> dict[str, Any]:
    """Select the lowest-risk eligible route, or HOLD if none is demonstrably safe."""
    if not isinstance(request, dict):
        return {"recommendation_only": True, "outcome": "hold", "selected_route": None,
                "reason_codes": ["INVALID_REQUEST"], "alternatives": []}
    routes = request.get("routes")
    if not isinstance(routes, list) or not routes:
        return {"recommendation_only": True, "outcome": "hold", "selected_route": None,
                "reason_codes": ["NO_ROUTE_CANDIDATES"], "alternatives": []}

    eligible: list[tuple[tuple[int, int, int, str], str]] = []
    rejected: list[str] = []
    for route in routes:
        if not isinstance(route, dict) or not isinstance(route.get("id"), str) or not route["id"]:
            rejected.append("MALFORMED_ROUTE")
            continue
        missing = [flag for flag in BLOCKING_FLAGS if route.get(flag) is not True]
        if missing:
            rejected.append("ROUTE_UNPROVEN:" + route["id"] + ":" + ",".join(missing))
            continue
        # Numeric inputs are deliberately bounded; lower impact and fewer
        # external dependencies are preferred, followed by stronger locality.
        impact = route.get("blast_radius")
        dependencies = route.get("external_dependencies")
        locality = route.get("locality_rank")
        if (not isinstance(impact, int) or isinstance(impact, bool) or not 0 <= impact <= 100
                or not isinstance(dependencies, int) or isinstance(dependencies, bool)
                or not 0 <= dependencies <= 100
                or not isinstance(locality, int) or isinstance(locality, bool)
                or not 0 <= locality <= 100):
            rejected.append("ROUTE_METRICS_INVALID:" + route["id"])
            continue
        score = (impact, dependencies, locality, route["id"])
        eligible.append((score, route["id"]))

    if not eligible:
        return {"recommendation_only": True, "outcome": "hold", "selected_route": None,
                "reason_codes": ["NO_ROUTE_PROVEN_SAFE", *sorted(set(rejected))],
                "alternatives": []}

    eligible.sort()
    selected = eligible[0][1]
    return {
        "recommendation_only": True,
        "outcome": "recommend",
        "selected_route": selected,
        "reason_codes": ["LOWEST_RISK_ELIGIBLE_ROUTE", "ADVISORY_ONLY"],
        "alternatives": [route_id for _, route_id in eligible[1:]],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("request", nargs="?", default="-", help="JSON file, or - for stdin")
    args = parser.parse_args()
    try:
        raw = sys.stdin.read() if args.request == "-" else open(args.request, encoding="utf-8").read()
        result = select_route(json.loads(raw))
    except (OSError, json.JSONDecodeError) as exc:
        print(json.dumps({"recommendation_only": True, "outcome": "hold",
                          "selected_route": None, "reason_codes": ["INVALID_INPUT"],
                          "alternatives": []}))
        print(f"fsa-safest-route: {exc}", file=sys.stderr)
        return 2
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
