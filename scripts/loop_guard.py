#!/usr/bin/env python3
"""Provider-neutral, observe-only repetition detector for FSA operations.

The ledger stores metadata and SHA-256 fingerprints only; callers must not pass
credentials or sensitive payloads. This first adapter detects repeated
operations that show no progress. It never blocks, retries, cancels, or writes
to external services.
"""
from __future__ import annotations

import argparse
import fcntl
import hashlib
import json
import math
import os
import tempfile
import time
import uuid
from pathlib import Path
from typing import Any

SCHEMA_VERSION = 1
DEFAULT_WINDOW_SECONDS = 900
DEFAULT_THRESHOLD = 3
DEFAULT_MAX_EVENTS = 5000
MAX_LEDGER_BYTES = 4 * 1024 * 1024
MAX_RETAINED_EVENTS = 50000
MAX_FIELD_CHARS = 2048


def _canonical_hash(value: Any) -> str:
    encoded = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


def _load_events(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    if path.stat().st_size > MAX_LEDGER_BYTES:
        raise ValueError(f"ledger exceeds {MAX_LEDGER_BYTES} byte safety limit")
    events: list[dict[str, Any]] = []
    with path.open("r", encoding="utf-8") as stream:
        for line in stream:
            try:
                item = json.loads(line)
            except json.JSONDecodeError:
                continue
            if isinstance(item, dict) and item.get("schema_version") == SCHEMA_VERSION:
                events.append(item)
    return events


def _has_causal_repeat(
    events: list[dict[str, Any]],
    parent_operation_id: str,
    operation_hash: str,
    progress_hash: str,
) -> bool:
    """Return true when the parent chain already contains this no-progress operation."""
    by_id = {str(item.get("operation_id")): item for item in events if item.get("operation_id")}
    seen: set[str] = set()
    current = parent_operation_id
    while current and current not in seen:
        seen.add(current)
        ancestor = by_id.get(current)
        if ancestor is None:
            return False
        if (
            ancestor.get("operation_fingerprint") == operation_hash
            and ancestor.get("progress_fingerprint") == progress_hash
        ):
            return True
        current = str(ancestor.get("parent_operation_id") or "")
    return False


def record_operation(
    ledger: Path,
    *,
    engine: str,
    action: str,
    target: str,
    request_fingerprint: str,
    progress: str = "",
    provider: str = "agnostic",
    repository: str = "",
    actor: str = "",
    correlation_id: str = "",
    parent_operation_id: str = "",
    attempt: int = 1,
    max_attempts: int | None = None,
    state_before: str = "",
    state_after: str = "",
    evidence_ref: str = "",
    window_seconds: int = DEFAULT_WINDOW_SECONDS,
    threshold: int = DEFAULT_THRESHOLD,
    max_events: int = DEFAULT_MAX_EVENTS,
    now: float | None = None,
) -> dict[str, Any]:
    """Append an event and report repeated identical work with unchanged progress."""
    if not all((engine, action, target, request_fingerprint)):
        raise ValueError("engine, action, target, and request_fingerprint are required")
    text_fields = (
        engine, action, target, request_fingerprint, progress, provider, repository,
        actor, correlation_id, parent_operation_id, state_before, state_after, evidence_ref,
    )
    if any(len(value) > MAX_FIELD_CHARS for value in text_fields):
        raise ValueError(f"operation metadata fields must be <= {MAX_FIELD_CHARS} characters")
    if window_seconds < 1 or threshold < 2 or not 1 <= max_events <= MAX_RETAINED_EVENTS:
        raise ValueError(f"window_seconds must be positive, threshold >= 2, and max_events <= {MAX_RETAINED_EVENTS}")
    if attempt < 1 or (max_attempts is not None and max_attempts < 1):
        raise ValueError("attempt and max_attempts must be positive")
    timestamp = time.time() if now is None else now
    if not math.isfinite(timestamp):
        raise ValueError("timestamp must be finite")
    identity = {
        "engine": engine,
        "provider": provider,
        "action": action,
        "target": target,
        "request_fingerprint": request_fingerprint,
        "repository": repository,
    }
    operation_hash = _canonical_hash(identity)
    progress_hash = _canonical_hash({"progress": progress, "state_after": state_after})
    event = {
        "schema_version": SCHEMA_VERSION,
        "operation_id": str(uuid.uuid4()),
        "timestamp": timestamp,
        **{key: value for key, value in identity.items() if key != "request_fingerprint"},
        "request_fingerprint_hash": _canonical_hash(request_fingerprint),
        "actor": actor,
        "correlation_id": correlation_id or str(uuid.uuid4()),
        "parent_operation_id": parent_operation_id,
        "attempt": attempt,
        "max_attempts": max_attempts,
        "state_before": state_before,
        "state_after": state_after,
        "evidence_ref": evidence_ref,
        "operation_fingerprint": operation_hash,
        "progress_fingerprint": progress_hash,
    }

    ledger.parent.mkdir(parents=True, exist_ok=True)
    lock_path = ledger.with_suffix(ledger.suffix + ".lock")
    with lock_path.open("a", encoding="utf-8") as lock:
        fcntl.flock(lock.fileno(), fcntl.LOCK_EX)
        events = _load_events(ledger)
        if parent_operation_id and not correlation_id:
            for parent_event in reversed(events):
                if parent_event.get("operation_id") == parent_operation_id:
                    event["correlation_id"] = parent_event.get("correlation_id") or event["correlation_id"]
                    break
        recent = [
            item for item in events
            if timestamp - float(item.get("timestamp", 0)) <= window_seconds
            and timestamp >= float(item.get("timestamp", 0))
            and item.get("operation_fingerprint") == operation_hash
            and item.get("progress_fingerprint") == progress_hash
        ]
        count = len(recent) + 1
        event["repeat_count"] = count
        event["suspected_loop"] = count >= threshold
        event["confidence"] = "high" if count >= threshold + 1 else ("medium" if count >= threshold else "low")
        event["causal_cycle"] = bool(parent_operation_id) and _has_causal_repeat(
            events, parent_operation_id, operation_hash, progress_hash
        )
        event["retry_exhausted"] = max_attempts is not None and attempt >= max_attempts
        classifications = []
        if event["suspected_loop"]:
            classifications.append("repeated-no-progress")
        if event["causal_cycle"]:
            classifications.append("causal-cycle")
        if event["retry_exhausted"]:
            classifications.append("retry-exhausted")
        event["classifications"] = classifications
        events.append(event)
        events = events[-max_events:]
        serialized = [json.dumps(item, sort_keys=True) + "\n" for item in events]
        total_bytes = sum(len(line.encode("utf-8")) for line in serialized)
        while serialized and total_bytes > MAX_LEDGER_BYTES:
            if len(serialized) == 1:
                raise ValueError("single event exceeds ledger byte safety limit")
            removed = serialized.pop(0)
            events.pop(0)
            total_bytes -= len(removed.encode("utf-8"))

        fd, temporary_name = tempfile.mkstemp(prefix=ledger.name + ".", dir=str(ledger.parent))
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as output:
                for line in serialized:
                    output.write(line)
                output.flush()
                os.fsync(output.fileno())
            os.replace(temporary_name, ledger)
        finally:
            if os.path.exists(temporary_name):
                os.unlink(temporary_name)
        fcntl.flock(lock.fileno(), fcntl.LOCK_UN)

    return {
        "schema_version": SCHEMA_VERSION,
        "operation_id": event["operation_id"],
        "operation_fingerprint": operation_hash,
        "repeat_count": count,
        "threshold": threshold,
        "window_seconds": window_seconds,
        "suspected_loop": event["suspected_loop"],
        "confidence": event["confidence"],
        "correlation_id": event["correlation_id"],
        "causal_cycle": event["causal_cycle"],
        "retry_exhausted": event["retry_exhausted"],
        "classifications": event["classifications"],
        "mode": "observe-only",
        "action_taken": "recorded",
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ledger", default=os.environ.get("FSA_LOOP_LEDGER", ".fsa/loop-events.jsonl"))
    parser.add_argument("--engine", required=True)
    parser.add_argument("--action", required=True)
    parser.add_argument("--target", required=True, help="Normalized resource identity; do not include secrets")
    parser.add_argument("--request-fingerprint", required=True, help="Caller-provided non-secret request identity")
    parser.add_argument("--progress", default="", help="Cursor, page token, state version, or other progress marker")
    parser.add_argument("--provider", default="agnostic")
    parser.add_argument("--repository", default="")
    parser.add_argument("--actor", default="")
    parser.add_argument("--correlation-id", default="")
    parser.add_argument("--parent-operation-id", default="")
    parser.add_argument("--attempt", type=int, default=1)
    parser.add_argument("--max-attempts", type=int)
    parser.add_argument("--state-before", default="")
    parser.add_argument("--state-after", default="")
    parser.add_argument("--evidence-ref", default="", help="Non-sensitive evidence locator; never raw payload")
    parser.add_argument("--window-seconds", type=int, default=DEFAULT_WINDOW_SECONDS)
    parser.add_argument("--threshold", type=int, default=DEFAULT_THRESHOLD)
    parser.add_argument("--max-events", type=int, default=DEFAULT_MAX_EVENTS)
    args = parser.parse_args()

    result = record_operation(
        Path(args.ledger), engine=args.engine, action=args.action, target=args.target,
        request_fingerprint=args.request_fingerprint, progress=args.progress,
        provider=args.provider, repository=args.repository, actor=args.actor,
        correlation_id=args.correlation_id, parent_operation_id=args.parent_operation_id,
        attempt=args.attempt, max_attempts=args.max_attempts,
        state_before=args.state_before, state_after=args.state_after, evidence_ref=args.evidence_ref,
        window_seconds=args.window_seconds, threshold=args.threshold, max_events=args.max_events,
    )
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
