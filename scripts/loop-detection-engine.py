#!/usr/bin/env python3
"""Provider-neutral, observe-only loop detector for FSA.

The journal stores normalized fingerprints and correlation metadata only. It never
stores request/response payloads, credentials, or provider tokens. Detection is
advisory: this command never cancels, blocks, retries, dispatches, or mutates work.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

VERSION = 1
ALLOWED_FIELDS = {
    "operation_id", "parent_id", "actor", "engine", "workflow", "repository",
    "provider", "action", "target", "request_fingerprint",
    "response_fingerprint", "progress_marker", "cursor", "idempotency_key",
    "attempt", "timestamp", "state_before", "state_after", "evidence_ref",
}
REQUIRED_FIELDS = {
    "operation_id", "actor", "engine", "provider", "action", "target",
    "request_fingerprint", "timestamp",
}
HEX_DIGEST = re.compile(r"^(?:sha256:)?[0-9a-f]{16,128}$", re.IGNORECASE)


class EventError(ValueError):
    pass


def parse_time(value: str) -> datetime:
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except (TypeError, ValueError) as exc:
        raise EventError("timestamp must be ISO-8601") from exc
    if parsed.tzinfo is None:
        raise EventError("timestamp must include a timezone")
    return parsed.astimezone(timezone.utc)


def normalize_event(raw: Any) -> dict[str, Any]:
    if not isinstance(raw, dict):
        raise EventError("event must be a JSON object")
    unknown = sorted(set(raw) - ALLOWED_FIELDS)
    if unknown:
        raise EventError("unsupported event fields: " + ", ".join(unknown))
    missing = sorted(REQUIRED_FIELDS - set(raw))
    if missing:
        raise EventError("missing required fields: " + ", ".join(missing))
    event = dict(raw)
    for field in REQUIRED_FIELDS - {"timestamp"}:
        if not isinstance(event[field], str) or not event[field].strip():
            raise EventError(f"{field} must be a non-empty string")
        if len(event[field]) > 512 or any(ord(ch) < 32 for ch in event[field]):
            raise EventError(f"{field} contains invalid characters or is too long")
    if not HEX_DIGEST.fullmatch(event["request_fingerprint"]):
        raise EventError("request_fingerprint must be a precomputed SHA-256-style digest")
    for field in ("response_fingerprint",):
        value = event.get(field)
        if value is not None and not HEX_DIGEST.fullmatch(str(value)):
            raise EventError(f"{field} must be a precomputed SHA-256-style digest")
    event["timestamp"] = parse_time(event["timestamp"]).isoformat()
    for field in ("progress_marker", "cursor", "idempotency_key", "parent_id",
                  "workflow", "repository", "state_before", "state_after", "evidence_ref"):
        value = event.get(field)
        if value is not None and (not isinstance(value, str) or len(value) > 512):
            raise EventError(f"{field} must be a string no longer than 512 characters")
    attempt = event.get("attempt")
    if attempt is not None and (not isinstance(attempt, int) or attempt < 1):
        raise EventError("attempt must be a positive integer")
    # Explicitly retain only normalized metadata; raw payloads are rejected above.
    return event


def scope_key(event: dict[str, Any]) -> tuple[str, ...]:
    return tuple(str(event.get(k, "")) for k in (
        "actor", "engine", "provider", "action", "target", "request_fingerprint"
    ))


def made_progress(previous: dict[str, Any], current: dict[str, Any]) -> bool:
    # A changing cursor is legitimate pagination; changing state/response/progress
    # is evidence of progress even when the request shape is otherwise identical.
    for key in ("cursor", "progress_marker", "response_fingerprint", "state_after"):
        if current.get(key) != previous.get(key) and (
            current.get(key) is not None or previous.get(key) is not None
        ):
            return True
    return False


def load_events(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    events = []
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            continue
        try:
            item = json.loads(line)
            if not isinstance(item, dict) or item.get("schema_version") != VERSION:
                raise ValueError("unsupported journal record")
            events.append(item["event"])
        except (json.JSONDecodeError, KeyError, ValueError) as exc:
            raise EventError(f"invalid journal record at line {number}: {exc}") from exc
    return events


def write_events(path: Path, events: list[dict[str, Any]], max_events: int) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    retained = events[-max_events:]
    fd, temp_name = tempfile.mkstemp(prefix=path.name + ".", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            for event in retained:
                handle.write(json.dumps(
                    {"schema_version": VERSION, "event": event},
                    sort_keys=True, separators=(",", ":")
                ) + "\n")
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temp_name, path)
    finally:
        if os.path.exists(temp_name):
            os.unlink(temp_name)


def evaluate(event: dict[str, Any], history: list[dict[str, Any]],
             threshold: int, window_seconds: int) -> dict[str, Any]:
    now = parse_time(event["timestamp"])
    cutoff = now - timedelta(seconds=window_seconds)
    matching = []
    previous = None
    for item in history:
        if scope_key(item) != scope_key(event):
            continue
        item_time = parse_time(item["timestamp"])
        if cutoff <= item_time <= now:
            if previous is not None and made_progress(previous, item):
                matching = []
            matching.append(item)
            previous = item
    if previous is not None and made_progress(previous, event):
        matching = []
    repeat_count = len(matching) + 1
    detected = repeat_count >= threshold
    return {
        "schema_version": VERSION,
        "mode": "observe-only",
        "classification": "repeated-no-progress" if detected else "no-loop-detected",
        "suspected_loop": detected,
        "confidence": "high" if detected else "none",
        "repeat_count": repeat_count,
        "threshold": threshold,
        "window_seconds": window_seconds,
        "operation_id": event["operation_id"],
        "evidence": {
            "scope": {
                "actor": event["actor"], "engine": event["engine"],
                "provider": event["provider"], "action": event["action"],
                "target": event["target"],
                "request_fingerprint": event["request_fingerprint"],
            },
            "progress_marker": event.get("progress_marker"),
            "cursor": event.get("cursor"),
            "response_fingerprint": event.get("response_fingerprint"),
            "correlated_operation_ids": [x["operation_id"] for x in matching],
        },
        "action": "record-and-continue",
        "automatic_mutation": False,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--state", type=Path, default=Path(".fsa-loop-events.jsonl"))
    parser.add_argument("--threshold", type=int, default=3)
    parser.add_argument("--window-seconds", type=int, default=900)
    parser.add_argument("--max-events", type=int, default=2000)
    args = parser.parse_args(argv)
    if args.threshold < 2 or args.window_seconds < 1 or args.max_events < args.threshold:
        parser.error("threshold must be >=2, window-seconds >=1, and max-events >= threshold")
    try:
        raw = json.load(sys.stdin)
        event = normalize_event(raw)
        history = load_events(args.state)
        result = evaluate(event, history, args.threshold, args.window_seconds)
        write_events(args.state, history + [event], args.max_events)
    except (EventError, json.JSONDecodeError, OSError) as exc:
        print(json.dumps({"error": str(exc), "automatic_mutation": False}), file=sys.stderr)
        return 2
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
