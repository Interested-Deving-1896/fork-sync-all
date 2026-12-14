#!/usr/bin/env python3
"""Offline-only provider-neutral agent-session snapshot normalizer."""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

STATES = {"created", "queued", "active", "waiting_for_input", "completed", "failed", "cancelled", "stopped", "archived", "stale", "unknown", "unsupported"}
CAPS = {"supported", "unsupported", "unknown", "human_mediated"}
INTENTS = {"steer", "resume", "stop", "archive", "approve", "reject"}
FORBIDDEN = {"prompt", "prompts", "response", "responses", "transcript", "transcripts", "chain_of_thought", "reasoning_trace", "tool_arguments", "tool_args", "secret", "token", "password", "private_key", "cookie"}
TOP_LEVEL = {"schema_version", "snapshot_id", "observed_at", "provider", "account", "repository", "workspace", "session_id", "parent_operation_id", "correlation_ids", "base_revision", "agent_id", "model_id", "harness_id", "runner_profile_id", "session_mode", "tool_approval_mode", "state", "capabilities", "events", "requested_intents", "provenance"}
EVENT_FIELDS = {"event_id", "event_type", "occurred_at", "sequence", "reported_state", "source_revision"}
INTENT_FIELDS = {"intent", "capability"}
PROVENANCE_FIELDS = {"source", "source_revision"}


class SnapshotError(ValueError):
    """Raised when an untrusted snapshot violates the input contract."""


def reject_sensitive(value: Any, path: str = "$") -> None:
    if isinstance(value, dict):
        for key, child in value.items():
            normalized = str(key).strip().lower().replace("-", "_")
            if normalized in FORBIDDEN:
                raise SnapshotError(f"prohibited sensitive field: {path}.{key}")
            reject_sensitive(child, f"{path}.{key}")
    elif isinstance(value, list):
        for index, child in enumerate(value):
            reject_sensitive(child, f"{path}[{index}]")


def require_object(value: Any, name: str) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise SnapshotError(f"{name} must be an object")
    return value


def reject_unknown_fields(value: dict[str, Any], allowed: set[str], path: str) -> None:
    unknown = sorted(set(value) - allowed)
    if unknown:
        raise SnapshotError(f"unknown fields in {path}: {', '.join(unknown)}")


def nonempty(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


def parse_time(value: Any, field: str) -> datetime:
    if not nonempty(value):
        raise SnapshotError(f"{field} must be an ISO-8601 date-time")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise SnapshotError(f"{field} must be an ISO-8601 date-time") from exc
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise SnapshotError(f"{field} must include a UTC offset")
    return parsed.astimezone(timezone.utc)


def optional_string(snapshot: dict[str, Any], key: str) -> str | None:
    value = snapshot.get(key)
    if value is None:
        return None
    if not nonempty(value):
        raise SnapshotError(f"{key} must be a non-empty string when supplied")
    return value


def normalize_snapshot(snapshot: dict[str, Any]) -> dict[str, Any]:
    require_object(snapshot, "snapshot")
    reject_sensitive(snapshot)
    reject_unknown_fields(snapshot, TOP_LEVEL, "snapshot")

    if type(snapshot.get("schema_version")) is not int or snapshot["schema_version"] != 1:
        raise SnapshotError("schema_version must be integer 1")
    required = ("snapshot_id", "observed_at", "provider", "account", "session_id", "state")
    missing = [key for key in required if not nonempty(snapshot.get(key))]
    if missing:
        raise SnapshotError("missing required fields: " + ", ".join(missing))

    observed_at = parse_time(snapshot["observed_at"], "observed_at")
    if not isinstance(snapshot["state"], str) or snapshot["state"] not in STATES:
        raise SnapshotError("unrecognized normalized session state")

    for key in ("repository", "workspace", "parent_operation_id", "base_revision", "agent_id", "model_id", "harness_id", "runner_profile_id"):
        optional_string(snapshot, key)

    session_mode = snapshot.get("session_mode", "unknown")
    approval_mode = snapshot.get("tool_approval_mode", "unknown")
    if not nonempty(session_mode) or not nonempty(approval_mode):
        raise SnapshotError("session_mode and tool_approval_mode must be non-empty strings")

    raw_capabilities = snapshot.get("capabilities", {})
    require_object(raw_capabilities, "capabilities")
    capabilities: dict[str, str] = {}
    for key, value in sorted(raw_capabilities.items()):
        if not nonempty(key) or not isinstance(value, str) or value not in CAPS:
            raise SnapshotError(f"invalid capability: {key!r}")
        capabilities[key] = value

    raw_events = snapshot.get("events", [])
    if not isinstance(raw_events, list):
        raise SnapshotError("events must be an array")
    seen: set[str] = set()
    events: list[dict[str, Any]] = []
    duplicates: set[str] = set()
    previous_sequence: int | None = None
    previous_time: datetime | None = None
    ordering_unverified = False
    for event in raw_events:
        require_object(event, "event")
        reject_unknown_fields(event, EVENT_FIELDS, "event")
        event_id, event_type = event.get("event_id"), event.get("event_type")
        if not nonempty(event_id) or not nonempty(event_type):
            raise SnapshotError("event requires non-empty event_id and event_type")
        occurred_at = parse_time(event.get("occurred_at"), "event.occurred_at")
        if event_id in seen:
            duplicates.add(event_id)
            continue
        seen.add(event_id)
        sequence = event.get("sequence")
        if sequence is not None and (type(sequence) is not int or sequence < 0):
            raise SnapshotError("event sequence must be a non-negative integer")
        if sequence is not None and previous_sequence is not None and sequence <= previous_sequence:
            ordering_unverified = True
        if previous_time is not None and occurred_at < previous_time:
            ordering_unverified = True
        if sequence is not None:
            previous_sequence = sequence
        previous_time = occurred_at
        reported_state = event.get("reported_state")
        if reported_state is not None and not isinstance(reported_state, str):
            raise SnapshotError("event reported_state must be a string")
        source_revision = event.get("source_revision")
        if source_revision is not None and not nonempty(source_revision):
            raise SnapshotError("event source_revision must be a non-empty string")
        digest = hashlib.sha256("\0".join((snapshot["provider"], snapshot["session_id"], event_id)).encode()).hexdigest()
        events.append({
            "event_id": event_id,
            "normalized_event_id": digest,
            "event_type": event_type,
            "occurred_at": event["occurred_at"],
            "sequence": sequence,
            "reported_state": reported_state if isinstance(reported_state, str) and reported_state in STATES else "unknown",
            "source_revision": source_revision,
        })

    raw_intents = snapshot.get("requested_intents", [])
    if not isinstance(raw_intents, list):
        raise SnapshotError("requested_intents must be an array")
    intents = []
    for intent_record in raw_intents:
        require_object(intent_record, "requested intent")
        reject_unknown_fields(intent_record, INTENT_FIELDS, "requested intent")
        intent, capability = intent_record.get("intent"), intent_record.get("capability")
        if not isinstance(intent, str) or intent not in INTENTS or not nonempty(capability):
            raise SnapshotError("invalid requested intent")
        intents.append({
            "intent": intent,
            "capability": capability,
            "status": capabilities.get(capability, "unknown"),
            "execution_performed": False,
        })

    provenance = snapshot.get("provenance", {})
    require_object(provenance, "provenance")
    reject_unknown_fields(provenance, PROVENANCE_FIELDS, "provenance")
    source = provenance.get("source", "caller_supplied_snapshot")
    source_revision = provenance.get("source_revision")
    if not nonempty(source):
        raise SnapshotError("provenance.source must be a non-empty string")
    if source_revision is not None and not nonempty(source_revision):
        raise SnapshotError("provenance.source_revision must be a non-empty string")

    correlation_ids = snapshot.get("correlation_ids", [])
    if not isinstance(correlation_ids, list) or any(not nonempty(item) for item in correlation_ids):
        raise SnapshotError("correlation_ids must contain non-empty strings")

    return {
        "schema_version": 1,
        "engine": "agnostic-agent-session",
        "snapshot_id": snapshot["snapshot_id"],
        "observed_at": snapshot["observed_at"],
        "provider": snapshot["provider"],
        "account": snapshot["account"],
        "repository": snapshot.get("repository"),
        "workspace": snapshot.get("workspace"),
        "session_id": snapshot["session_id"],
        "parent_operation_id": snapshot.get("parent_operation_id"),
        "correlation_ids": sorted(set(correlation_ids)),
        "base_revision": snapshot.get("base_revision"),
        "agent_id": snapshot.get("agent_id"),
        "model_id": snapshot.get("model_id"),
        "harness_id": snapshot.get("harness_id"),
        "runner_profile_id": snapshot.get("runner_profile_id"),
        "session_mode": session_mode,
        "tool_approval_mode": approval_mode,
        "state": snapshot["state"],
        "capabilities": capabilities,
        "events": events,
        "duplicate_event_ids": sorted(duplicates),
        "event_ordering": "unverified" if ordering_unverified else "as_supplied",
        "requested_intents": intents,
        "provenance": {
            "source": source,
            "source_revision": source_revision,
            "trust": "unverified_observation",
        },
        "privacy": {
            "transcripts_ingested": False,
            "prompts_ingested": False,
            "responses_ingested": False,
            "chain_of_thought_collected": False,
            "private_logs_ingested": False,
        },
        "verification": {
            "session_completion_is_task_verification": False,
            "agent_output_is_verified_evidence": False,
            "independent_verification_required": True,
        },
        "authorization": {
            "authorization_authority": "FSA #1011",
            "execution_authorized": False,
            "provider_control_authorized": False,
            "workflow_dispatch_authorized": False,
        },
        "side_effects": {
            "read_only": True,
            "network_calls": False,
            "provider_writes": False,
            "session_control_performed": False,
            "dispatch_performed": False,
            "registry_activation_performed": False,
        },
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", required=True)
    args = parser.parse_args()
    try:
        snapshot = json.loads(Path(args.input).read_text(encoding="utf-8"))
        result = normalize_snapshot(snapshot)
    except (OSError, json.JSONDecodeError, SnapshotError) as exc:
        print(f"agent-session-engine: {exc}", file=sys.stderr)
        return 2
    sys.stdout.write(json.dumps(result, indent=2, sort_keys=True) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
