#!/usr/bin/env python3
"""Build deterministic, read-only ASE plans from explicitly pinned snapshots.

This planner never contacts providers or mutates repositories/files. Its
operations are proposals only; execution is intentionally not implemented.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
from typing import Any


ALLOWED_MODES = {"observe", "compare", "plan", "verify"}
ALLOWED_AUTHORITY = {"source", "target", "none"}


class SnapshotError(ValueError):
    """Raised when a snapshot is malformed or unsafe to interpret."""


def validate_snapshot(snapshot: Any) -> None:
    if not isinstance(snapshot, dict):
        raise SnapshotError("snapshot root must be an object")
    required = {
        "schema_version", "request_id", "mode", "observed_at",
        "source", "target", "authority", "complete", "objects",
    }
    missing = sorted(required - snapshot.keys())
    if missing:
        raise SnapshotError("missing required fields: " + ", ".join(missing))
    if snapshot["schema_version"] != 1:
        raise SnapshotError("unsupported schema_version")
    if not isinstance(snapshot["request_id"], str) or not snapshot["request_id"]:
        raise SnapshotError("request_id must be a non-empty string")
    if not isinstance(snapshot["mode"], str) or snapshot["mode"] not in ALLOWED_MODES:
        raise SnapshotError("mode must be observe, compare, plan, or verify")
    if not isinstance(snapshot["authority"], str) or snapshot["authority"] not in ALLOWED_AUTHORITY:
        raise SnapshotError("authority must be source, target, or none")
    if not isinstance(snapshot["complete"], bool):
        raise SnapshotError("complete must be a boolean")
    if not isinstance(snapshot["observed_at"], str) or not snapshot["observed_at"]:
        raise SnapshotError("observed_at must be a non-empty timestamp string")
    for side in ("source", "target"):
        endpoint = snapshot[side]
        if not isinstance(endpoint, dict) or any(
            not isinstance(endpoint.get(key), str) or not endpoint[key]
            for key in ("provider", "identity", "revision")
        ):
            raise SnapshotError(f"{side} must declare provider, identity, and revision")
    if not isinstance(snapshot["objects"], list):
        raise SnapshotError("objects must be an array")
    seen: set[str] = set()
    for item in snapshot["objects"]:
        if not isinstance(item, dict):
            raise SnapshotError("each object entry must be an object")
        object_id = item.get("object_id")
        if not isinstance(object_id, str) or not object_id:
            raise SnapshotError("each object requires a non-empty object_id")
        if object_id in seen:
            raise SnapshotError(f"duplicate object_id: {object_id}")
        seen.add(object_id)
        for key in ("source_present", "target_present"):
            if not isinstance(item.get(key), bool):
                raise SnapshotError(f"{object_id}: {key} must be a boolean")
        for present_key, digest_key in (
            ("source_present", "source_digest"),
            ("target_present", "target_digest"),
        ):
            if item[present_key] and (
                not isinstance(item.get(digest_key), str) or not item[digest_key]
            ):
                raise SnapshotError(f"{object_id}: present object requires {digest_key}")


def build_plan(snapshot: dict[str, Any]) -> dict[str, Any]:
    """Return stable classifications and proposed operations; never execute."""
    validate_snapshot(snapshot)
    complete = snapshot["complete"]
    authority = snapshot["authority"]
    mode = snapshot["mode"]
    classifications: list[dict[str, str]] = []
    operations: list[dict[str, str]] = []
    blockers: list[dict[str, str]] = []

    for item in sorted(snapshot["objects"], key=lambda value: value["object_id"]):
        object_id = item["object_id"]
        source_present = item["source_present"]
        target_present = item["target_present"]
        source_digest = item.get("source_digest")
        target_digest = item.get("target_digest")

        if not complete:
            classification = "unknown"
            reason = "incomplete-inventory"
        elif source_present and target_present and source_digest == target_digest:
            classification = "identical"
            reason = ""
        elif source_present and target_present:
            classification = "divergent"
            reason = "authority-required"
        elif source_present:
            classification = "source-only"
            reason = "target-creation-requires-source-authority"
        elif target_present:
            classification = "target-only"
            reason = "source-creation-requires-target-authority"
        else:
            classification = "absent-on-both-sides"
            reason = "no-op"

        classifications.append({"object_id": object_id, "classification": classification})
        if classification in {"identical", "absent-on-both-sides"}:
            continue
        if not complete:
            blockers.append({"object_id": object_id, "reason": reason})
            continue
        if authority == "none":
            blockers.append({"object_id": object_id, "reason": "authority-not-declared"})
            continue

        action = None
        if authority == "source" and classification in {"source-only", "divergent"}:
            action = "would-copy-source-to-target"
        elif authority == "target" and classification in {"target-only", "divergent"}:
            action = "would-copy-target-to-source"
        else:
            blockers.append({"object_id": object_id, "reason": reason})
        if action and mode == "plan":
            operations.append({"object_id": object_id, "proposal": action})

    return {
        "schema_version": 1,
        "request_id": snapshot["request_id"],
        "mode": mode,
        "source_revision": snapshot["source"]["revision"],
        "target_revision": snapshot["target"]["revision"],
        "complete": complete,
        "execution_enabled": False,
        "classifications": classifications,
        "proposed_operations": operations,
        "blockers": blockers,
        "summary": {
            "objects": len(classifications),
            "proposals": len(operations),
            "blocked": len(blockers),
            "verified": 0,
        },
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", required=True, help="Path to a JSON snapshot")
    args = parser.parse_args(argv)
    try:
        snapshot = json.loads(Path(args.input).read_text(encoding="utf-8"))
        result = build_plan(snapshot)
    except (OSError, json.JSONDecodeError, SnapshotError) as exc:
        print(json.dumps({"error": str(exc)}, sort_keys=True))
        return 2
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
