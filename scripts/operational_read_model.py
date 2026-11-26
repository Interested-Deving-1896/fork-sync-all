#!/usr/bin/env python3
"""Build a deterministic, read-only operational read model from event JSONL files."""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import sys
from pathlib import Path
from typing import Any

REQUIRED = {"schema_version", "event_id", "event_type", "source", "observed_at",
            "status", "freshness", "completeness", "evidence"}
EVENT_TYPES = {"workflow.run", "workflow.job", "workflow.step", "runner.capacity",
               "runner.queue", "provider.connectivity", "engine.health",
               "incident.signal", "adhoc.request"}
STATUSES = {"unknown", "queued", "in_progress", "success", "failure", "cancelled",
            "skipped", "online", "offline", "degraded", "planned",
            "awaiting_approval", "blocked", "completed"}
FRESHNESS = {"fresh", "stale", "unknown", "not_applicable"}
COMPLETENESS = {"complete", "partial", "unavailable", "unknown"}


def canonical(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def validate_event(event: Any, location: str) -> dict[str, Any]:
    if not isinstance(event, dict):
        raise ValueError(f"{location}: event must be a JSON object")
    missing = REQUIRED - event.keys()
    if missing:
        raise ValueError(f"{location}: missing required fields: {', '.join(sorted(missing))}")
    if event["schema_version"] != 1:
        raise ValueError(f"{location}: unsupported schema_version")
    if not isinstance(event["event_id"], str) or not event["event_id"]:
        raise ValueError(f"{location}: event_id must be a non-empty string")
    if not isinstance(event["event_type"], str) or event["event_type"] not in EVENT_TYPES:
        raise ValueError(f"{location}: unsupported event_type")
    if not isinstance(event["status"], str) or event["status"] not in STATUSES:
        raise ValueError(f"{location}: unsupported status")
    if not isinstance(event["source"], dict) or not all(
        isinstance(event["source"].get(k), str) and event["source"][k]
        for k in ("engine", "provider", "collector")
    ):
        raise ValueError(f"{location}: source provenance is incomplete")
    if not isinstance(event["observed_at"], str) or not event["observed_at"]:
        raise ValueError(f"{location}: observed_at must be a non-empty timestamp")
    try:
        observed = dt.datetime.fromisoformat(event["observed_at"].replace("Z", "+00:00"))
        if observed.tzinfo is None:
            raise ValueError("timezone required")
    except ValueError as exc:
        raise ValueError(f"{location}: observed_at must be an ISO-8601 timestamp with timezone") from exc
    for field, allowed in (("freshness", FRESHNESS), ("completeness", COMPLETENESS)):
        value = event[field]
        if not isinstance(value, dict) or not isinstance(value.get("state"), str) or value.get("state") not in allowed:
            raise ValueError(f"{location}: {field}.state is missing or invalid")
    if not isinstance(event["evidence"], list):
        raise ValueError(f"{location}: evidence must be an array")
    for index, evidence in enumerate(event["evidence"]):
        if not isinstance(evidence, dict) or not all(
            isinstance(evidence.get(k), str) and evidence[k] for k in ("kind", "reference")
        ):
            raise ValueError(f"{location}: evidence[{index}] lacks kind/reference")
    return event


def collect_inputs(inputs: list[Path]) -> list[Path]:
    found: set[Path] = set()
    for item in inputs:
        if item.is_file():
            if item.suffix == ".jsonl":
                found.add(item)
            else:
                raise ValueError(f"input file is not .jsonl: {item}")
        elif item.is_dir():
            found.update(p for p in item.rglob("*.jsonl") if p.is_file())
        else:
            raise ValueError(f"input does not exist: {item}")
    if not found:
        raise ValueError("no JSONL event files found")
    return sorted(found, key=lambda p: p.as_posix())


def aggregate(inputs: list[Path], generated_at: str | None = None,
              max_events: int = 100_000, max_bytes: int = 64 * 1024 * 1024) -> dict[str, Any]:
    files = collect_inputs(inputs)
    events_by_id: dict[str, tuple[str, dict[str, Any]]] = {}
    source_files = []
    total_bytes = 0
    for path in files:
        size = path.stat().st_size
        total_bytes += size
        if total_bytes > max_bytes:
            raise ValueError(f"input exceeds configured byte limit ({max_bytes})")
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        source_files.append({"path": path.as_posix(), "sha256": digest, "bytes": size})
        with path.open(encoding="utf-8") as stream:
            for line_number, line in enumerate(stream, 1):
                if not line.strip():
                    continue
                location = f"{path}:{line_number}"
                try:
                    event = validate_event(json.loads(line), location)
                except json.JSONDecodeError as exc:
                    raise ValueError(f"{location}: invalid JSON: {exc.msg}") from exc
                event_id = event["event_id"]
                encoded = canonical(event)
                previous = events_by_id.get(event_id)
                if previous and previous[0] != encoded:
                    raise ValueError(f"conflicting duplicate event_id: {event_id}")
                events_by_id[event_id] = (encoded, event)
                if len(events_by_id) > max_events:
                    raise ValueError(f"event count exceeds configured limit ({max_events})")

    events = [entry[1] for entry in events_by_id.values()]
    events.sort(key=lambda e: (e["observed_at"], e["event_type"], e["event_id"]))
    freshness_states = [e["freshness"]["state"] for e in events]
    completeness_states = [e["completeness"]["state"] for e in events]
    freshness = ("unknown" if "unknown" in freshness_states else
                 "stale" if "stale" in freshness_states else
                 "fresh" if freshness_states and all(s in {"fresh", "not_applicable"} for s in freshness_states)
                 else "not_applicable")
    completeness = ("unavailable" if "unavailable" in completeness_states else
                    "unknown" if "unknown" in completeness_states else
                    "partial" if "partial" in completeness_states else
                    "complete" if completeness_states else "unknown")
    by_type: dict[str, int] = {}
    by_status: dict[str, int] = {}
    for event in events:
        by_type[event["event_type"]] = by_type.get(event["event_type"], 0) + 1
        by_status[event["status"]] = by_status.get(event["status"], 0) + 1
    generated = generated_at or dt.datetime.now(dt.timezone.utc).isoformat().replace("+00:00", "Z")
    return {
        "model_version": 1,
        "generated_at": generated,
        "read_only": True,
        "event_count": len(events),
        "source_file_count": len(source_files),
        "freshness": {"state": freshness},
        "completeness": {"state": completeness},
        "summary": {"by_event_type": dict(sorted(by_type.items())),
                    "by_status": dict(sorted(by_status.items()))},
        "sources": source_files,
        "events": events,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", action="append", required=True, type=Path,
                        help="JSONL file or directory; repeat to combine sources")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--generated-at", help="Fixed ISO timestamp for reproducible builds")
    parser.add_argument("--max-events", type=int, default=100_000)
    parser.add_argument("--max-bytes", type=int, default=64 * 1024 * 1024)
    args = parser.parse_args()
    if args.max_events < 1 or args.max_bytes < 1:
        parser.error("limits must be positive")
    try:
        model = aggregate(args.input, args.generated_at, args.max_events, args.max_bytes)
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(model, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    except (OSError, UnicodeError, ValueError) as exc:
        print(f"operational-read-model: {exc}", file=sys.stderr)
        return 1
    print(f"operational-read-model: {model['event_count']} events from {model['source_file_count']} files")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
