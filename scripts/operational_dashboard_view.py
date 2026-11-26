#!/usr/bin/env python3
"""Project the operational read model into a safe, read-only dashboard payload."""
from __future__ import annotations

import argparse
import datetime as dt
import json
import sys
from pathlib import Path
from typing import Any

EVENT_TYPES = {"workflow.run", "workflow.job", "workflow.step", "runner.capacity",
               "runner.queue", "provider.connectivity", "engine.health",
               "incident.signal", "adhoc.request"}
VALID_STATUSES = {"unknown", "queued", "in_progress", "success", "failure", "cancelled",
                  "skipped", "online", "offline", "degraded", "planned",
                  "awaiting_approval", "blocked", "completed"}
POSITIVE = {"success", "online", "completed"}
FAILED = {"failure", "blocked"}
UNKNOWN = {"unknown", "skipped"}
VALID_FRESHNESS = {"fresh", "stale", "unknown", "not_applicable"}
VALID_COMPLETENESS = {"complete", "partial", "unavailable", "unknown"}


def timestamp(value: Any, field: str) -> str:
    if not isinstance(value, str) or not value:
        raise ValueError(f"{field} must be a non-empty ISO-8601 timestamp")
    try:
        parsed = dt.datetime.fromisoformat(value.replace("Z", "+00:00"))
        if parsed.tzinfo is None:
            raise ValueError("timezone required")
    except ValueError as exc:
        raise ValueError(f"{field} must include an ISO-8601 timezone") from exc
    return value


def state_value(container: Any, field: str, allowed: set[str]) -> str:
    if not isinstance(container, dict):
        raise ValueError(f"{field} must be an object")
    value = container.get("state")
    if not isinstance(value, str) or value not in allowed:
        raise ValueError(f"{field}.state is invalid")
    return value


def safe_event(event: Any, index: int) -> dict[str, Any]:
    if not isinstance(event, dict):
        raise ValueError(f"events[{index}] must be an object")
    for key in ("event_id", "event_type", "status", "source", "observed_at", "evidence"):
        if key not in event:
            raise ValueError(f"events[{index}] is missing {key}")
    if not isinstance(event["event_id"], str) or not event["event_id"]:
        raise ValueError(f"events[{index}].event_id is invalid")
    if event["event_type"] not in EVENT_TYPES or event["status"] not in VALID_STATUSES:
        raise ValueError(f"events[{index}] type/status is invalid")
    if not isinstance(event["source"], dict):
        raise ValueError(f"events[{index}].source is invalid")
    source = event["source"]
    if not all(isinstance(source.get(k), str) and source[k] for k in ("engine", "provider", "collector")):
        raise ValueError(f"events[{index}].source provenance is incomplete")
    timestamp(event["observed_at"], f"events[{index}].observed_at")
    if not isinstance(event["evidence"], list):
        raise ValueError(f"events[{index}].evidence must be an array")
    # Evidence references are deliberately not copied into the client payload.
    # A future evidence resolver must authorize and redact them independently.
    evidence_kinds = set()
    for evidence_index, item in enumerate(event["evidence"]):
        if not isinstance(item, dict) or not all(
            isinstance(item.get(key), str) and item[key]
            for key in ("kind", "reference")
        ):
            raise ValueError(f"events[{index}].evidence[{evidence_index}] is invalid")
        evidence_kinds.add(item["kind"])
    evidence_kinds = sorted(evidence_kinds)
    result = {
        "event_id": event["event_id"],
        "event_type": event["event_type"],
        "status": event["status"],
        "observed_at": event["observed_at"],
        "source": {k: source[k] for k in ("engine", "provider", "collector")},
        "evidence_count": len(event["evidence"]),
        "evidence_kinds": evidence_kinds,
    }
    for key in ("repository", "workflow", "runner", "connectivity", "incident", "severity",
                "correlation_id", "causation_id"):
        value = event.get(key)
        if isinstance(value, (dict, str, int, float, bool)) and not isinstance(value, (list, tuple)):
            result[key] = value
    for key in ("freshness", "completeness"):
        if key in event:
            result[key] = event[key]
    return result


def dashboard_view(model: Any) -> dict[str, Any]:
    if not isinstance(model, dict) or model.get("read_only") is not True:
        raise ValueError("input must be a read-only operational read model")
    if model.get("model_version") != 1:
        raise ValueError("unsupported operational read-model version")
    generated_at = timestamp(model.get("generated_at"), "generated_at")
    freshness = state_value(model.get("freshness"), "freshness", VALID_FRESHNESS)
    completeness = state_value(model.get("completeness"), "completeness", VALID_COMPLETENESS)
    events = model.get("events")
    if not isinstance(events, list):
        raise ValueError("events must be an array")
    projected = [safe_event(event, i) for i, event in enumerate(events)]

    statuses = {event["status"] for event in projected}
    if not projected:
        overall = "unknown"
    elif "failure" in statuses or "blocked" in statuses or any(
        event.get("severity") == "critical" for event in projected
    ):
        overall = "failed"
    elif freshness == "unknown" or completeness in {"unknown", "unavailable"}:
        overall = "unknown"
    elif freshness == "stale":
        overall = "stale"
    elif completeness == "partial" or "degraded" in statuses:
        overall = "degraded"
    elif statuses & UNKNOWN:
        overall = "unknown"
    elif statuses <= POSITIVE and freshness in {"fresh", "not_applicable"} and completeness == "complete":
        overall = "healthy"
    else:
        overall = "active"

    by_type: dict[str, int] = {}
    by_status: dict[str, int] = {}
    source_coverage: dict[str, int] = {}
    for event in projected:
        by_type[event["event_type"]] = by_type.get(event["event_type"], 0) + 1
        by_status[event["status"]] = by_status.get(event["status"], 0) + 1
        provider = event["source"]["provider"]
        source_coverage[provider] = source_coverage.get(provider, 0) + 1

    sources = model.get("sources", [])
    if not isinstance(sources, list):
        raise ValueError("sources must be an array")
    return {
        "dashboard_contract_version": 1,
        "generated_at": generated_at,
        "read_only": True,
        "overall_state": overall,
        "freshness": {"state": freshness},
        "completeness": {"state": completeness},
        "event_count": len(projected),
        "source_file_count": len(sources),
        "summary": {
            "by_event_type": dict(sorted(by_type.items())),
            "by_status": dict(sorted(by_status.items())),
            "source_coverage": dict(sorted(source_coverage.items())),
        },
        "sources": [
            {k: item[k] for k in ("path", "sha256", "bytes") if k in item}
            for item in sources if isinstance(item, dict)
        ],
        "events": projected,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    try:
        model = json.loads(args.input.read_text(encoding="utf-8"))
        view = dashboard_view(model)
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(view, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    except (OSError, UnicodeError, json.JSONDecodeError, ValueError) as exc:
        print(f"operational-dashboard-view: {exc}", file=sys.stderr)
        return 1
    print(f"operational-dashboard-view: {view['event_count']} events; state={view['overall_state']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
