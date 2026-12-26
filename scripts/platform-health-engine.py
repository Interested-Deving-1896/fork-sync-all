#!/usr/bin/env python3
"""Offline, read-only platform health policy evaluator for FSA.

No network clients, credentials, provider writes, dispatches, or enforcement
side effects are implemented here. Inputs are normalized observations.
"""
from __future__ import annotations
import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

OFFICIAL = {"github-status", "gitlab-status"}
SECONDARY = {"statusgator"}
CROWD = {"downdetector"}
VALID = {"operational", "maintenance", "degraded", "partial_outage", "major_outage", "investigating", "monitoring", "resolved", "unknown"}
IMPAIRED = {"degraded", "partial_outage", "major_outage", "investigating", "monitoring"}

def parse_time(value):
    if not isinstance(value, str) or not value.strip():
        raise ValueError("observed_at must be a non-empty ISO-8601 timestamp")
    text = value.strip().replace("Z", "+00:00")
    parsed = datetime.fromisoformat(text)
    if parsed.tzinfo is None:
        raise ValueError("observed_at must include a timezone")
    return parsed.astimezone(timezone.utc)

def normalize(item, now, max_age_seconds):
    if not isinstance(item, dict):
        raise ValueError("each observation must be an object")
    source = item.get("source")
    if source not in OFFICIAL | SECONDARY | CROWD | {"synthetic"}:
        raise ValueError(f"unsupported source: {source!r}")
    state = item.get("status", "unknown")
    if state not in VALID:
        raise ValueError(f"unsupported status: {state!r}")
    observed = parse_time(item.get("observed_at"))
    age = (now - observed).total_seconds()
    fresh = -300 <= age <= max_age_seconds
    region = item.get("region")
    if region is not None and (not isinstance(region, str) or len(region) > 80):
        raise ValueError("region must be a short string")
    return {
        "provider": str(item.get("provider", "unknown")),
        "component": str(item.get("component", "unknown")),
        "source": source,
        "status": state if fresh else "unknown",
        "reported_status": state,
        "observed_at": observed.isoformat().replace("+00:00", "Z"),
        "fresh": fresh,
        "age_seconds": round(age, 3),
        "region": region,
        "reference": item.get("reference"),
    }

def evaluate(snapshot, now=None):
    if not isinstance(snapshot, dict) or snapshot.get("schema_version") != 1 or not isinstance(snapshot.get("observations"), list):
        raise ValueError("input must be a version 1 object containing an observations array")
    now = now or datetime.now(timezone.utc)
    if now.tzinfo is None:
        raise ValueError("now must be timezone-aware")
    max_age = snapshot.get("max_age_seconds", 900)
    if isinstance(max_age, bool) or not isinstance(max_age, int) or max_age < 1:
        raise ValueError("max_age_seconds must be a positive integer")
    observations = [normalize(x, now, max_age) for x in snapshot["observations"]]
    official = [x for x in observations if x["source"] in OFFICIAL and x["fresh"]]
    secondary = [x for x in observations if x["source"] in SECONDARY and x["fresh"]]
    crowd = [x for x in observations if x["source"] in CROWD and x["fresh"]]
    synthetic = [x for x in observations if x["source"] == "synthetic" and x["fresh"]]
    official_impaired = [x for x in official if x["status"] in IMPAIRED]
    official_maintenance = [x for x in official if x["status"] == "maintenance"]
    official_operational = [x for x in official if x["status"] in {"operational", "resolved"}]
    conflicts = bool(official_impaired and official_operational)
    if conflicts:
        mode, reason = "cautious", "conflicting-official-observations"
    elif official_impaired:
        mode, reason = "defer_nonurgent_writes", "official-provider-degradation"
    elif official_maintenance:
        mode, reason = "cautious", "official-maintenance"
    elif not official:
        mode, reason = "unknown", "no-fresh-official-observation"
    elif not official_operational:
        mode, reason = "unknown", "official-status-unknown"
    else:
        mode, reason = "normal", "official-provider-operational"
    crowd_impaired = [x for x in crowd if x["status"] in IMPAIRED]
    secondary_impaired = [x for x in secondary if x["status"] in IMPAIRED]
    # Crowd/aggregator reports remain evidence only; they never independently
    # declare an outage or change the official-provider policy decision.
    return {
        "schema_version": 1,
        "evaluated_at": now.astimezone(timezone.utc).isoformat().replace("+00:00", "Z"),
        "mode": mode,
        "reason": reason,
        "allow_local_offline_work": True,
        "allow_nonurgent_provider_writes": mode == "normal",
        "allow_high_impact_operations": False,
        "official_observation_count": len(official),
        "secondary_degraded_count": len(secondary_impaired),
        "crowd_degraded_count": len(crowd_impaired),
        "synthetic_observation_count": len(synthetic),
        "conflicting_official_observations": conflicts,
        "observations": observations,
        "limitations": [
            "This evaluator is offline and does not fetch or verify source data.",
            "Downdetector and StatusGator observations are supplementary and cannot override official status.",
            "API quota, authentication, permission, and repository-specific failures must be classified separately.",
            "No health result authorizes merges, releases, deployments, token changes, protected dispatches, or mirror propagation."
        ]
    }

def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path, help="normalized JSON snapshot")
    args = parser.parse_args(argv)
    try:
        with args.input.open(encoding="utf-8") as handle:
            result = evaluate(json.load(handle))
    except (OSError, json.JSONDecodeError, ValueError) as exc:
        print(json.dumps({"error": str(exc), "mode": "unknown"}))
        return 2
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
