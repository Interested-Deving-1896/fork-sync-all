#!/usr/bin/env python3
"""Deterministic, read-only planner for FSA GitHub PR <-> GitLab MR operations.

This module deliberately has no provider client and no mutation path. It only
validates a normalized operation and emits a plan.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

SHA_RE = re.compile(r"^[0-9a-fA-F]{7,64}$")
DIRECTIONS = {
    "github_to_gitlab": ("github", "gitlab"),
    "gitlab_to_github": ("gitlab", "github"),
}


class ContractError(ValueError):
    pass


def require(condition: bool, message: str) -> None:
    if not condition:
        raise ContractError(message)


def validate(payload: dict[str, Any]) -> None:
    require(isinstance(payload, dict), "operation must be a JSON object")
    required = {
        "schema_version", "operation_id", "direction", "mode", "dry_run",
        "source", "destination", "policy", "provenance",
    }
    require(required.issubset(payload), "missing required top-level fields")
    require(payload["schema_version"] == "1.0", "unsupported schema_version")
    require(payload["direction"] in DIRECTIONS, "unsupported direction")
    require(payload["mode"] == "plan", "only mode=plan is supported")
    require(payload["dry_run"] is True, "dry_run must be true")
    src_platform, dst_platform = DIRECTIONS[payload["direction"]]

    source = payload["source"]
    destination = payload["destination"]
    policy = payload["policy"]
    provenance = payload["provenance"]
    require(isinstance(source, dict), "source must be an object")
    require(isinstance(destination, dict), "destination must be an object")
    require(isinstance(policy, dict), "policy must be an object")
    require(isinstance(provenance, dict), "provenance must be an object")

    for field in ("platform", "host", "namespace", "repository", "object_number",
                  "url", "title", "description", "state", "draft",
                  "source_branch", "target_branch", "head_sha"):
        require(field in source, f"source.{field} is required")
    require(source["platform"] == src_platform, "source platform does not match direction")
    require(destination.get("platform") == dst_platform,
            "destination platform does not match direction")
    for field in ("host", "namespace", "repository", "target_branch"):
        require(isinstance(destination.get(field), str) and destination[field].strip(),
                f"destination.{field} must be a non-empty string")
    require(isinstance(source["object_number"], int) and source["object_number"] > 0,
            "source.object_number must be a positive integer")
    require(isinstance(source["title"], str) and source["title"].strip(),
            "source.title must be non-empty")
    require(source["state"] in {"open", "closed", "merged", "unknown"},
            "source.state is invalid")
    require(isinstance(source["draft"], bool), "source.draft must be boolean")
    require(isinstance(source["head_sha"], str) and SHA_RE.fullmatch(source["head_sha"]),
            "source.head_sha must be a full or abbreviated hexadecimal SHA")
    require(isinstance(source["source_branch"], str) and source["source_branch"],
            "source.source_branch is required")
    require(isinstance(source["target_branch"], str) and source["target_branch"],
            "source.target_branch is required")
    require(policy.get("allow_create") is False and policy.get("allow_update") is False,
            "plan-only policy must disable create and update")
    require(policy.get("authority") in {"github_canonical", "source_platform", "manual_review"},
            "policy.authority is invalid")
    require(policy.get("lifecycle_policy") in {"annotate_only", "manual_review"},
            "policy.lifecycle_policy is invalid")
    for field in ("source_url", "source_object_number", "source_head_sha",
                  "observed_at", "correlation_id", "idempotency_key"):
        require(field in provenance, f"provenance.{field} is required")
    require(provenance["source_object_number"] == source["object_number"],
            "provenance source object number mismatch")
    require(provenance["source_head_sha"] == source["head_sha"],
            "provenance source head SHA mismatch")
    require(isinstance(provenance["idempotency_key"], str)
            and len(provenance["idempotency_key"]) >= 16,
            "provenance.idempotency_key must contain at least 16 characters")
    counterpart = payload.get("existing_counterpart")
    if counterpart is not None:
        require(isinstance(counterpart, dict), "existing_counterpart must be an object or null")
        require(counterpart.get("platform") == dst_platform,
                "counterpart platform does not match destination")
        require(isinstance(counterpart.get("object_number"), int)
                and counterpart["object_number"] > 0,
                "counterpart.object_number must be positive")


def build_plan(payload: dict[str, Any]) -> dict[str, Any]:
    validate(payload)
    source = payload["source"]
    counterpart = payload.get("existing_counterpart")
    if counterpart is None:
        action = "would_create_counterpart"
        reason = "No linked counterpart was supplied; creation is planned but disabled by policy."
    else:
        source_changed = source["head_sha"] != counterpart.get("last_synced_source_sha")
        destination_head = counterpart.get("current_head_sha")
        destination_checkpoint = counterpart.get("last_synced_destination_sha")
        destination_changed = bool(destination_head and destination_checkpoint
                                   and destination_head != destination_checkpoint)
        if source_changed and destination_changed:
            action = "conflict"
            reason = "Both source and destination changed since the last common checkpoint."
        elif destination_changed:
            action = "manual_review"
            reason = "Destination changed independently; source-to-destination overwrite is blocked."
        elif source_changed:
            action = "would_update_counterpart"
            reason = "Source changed and destination has no detected independent change; update remains disabled by policy."
        else:
            action = "no_op"
            reason = "Source head matches the last synchronized source checkpoint."
    lifecycle = source["state"]
    lifecycle_note = (
        "Merged is source evidence only; never merge the counterpart automatically."
        if lifecycle == "merged" else
        "Closed remains distinct from merged; counterpart closure requires a separate lifecycle policy."
        if lifecycle == "closed" else
        "Lifecycle state is informational; destination-native approvals and checks remain authoritative."
    )
    return {
        "schema_version": "1.0",
        "operation_id": payload["operation_id"],
        "direction": payload["direction"],
        "dry_run": True,
        "execution_enabled": False,
        "mutation_performed": False,
        "action": action,
        "reason": reason,
        "source": {
            "platform": source["platform"],
            "url": source["url"],
            "object_number": source["object_number"],
            "head_sha": source["head_sha"],
        },
        "destination": {
            "platform": payload["destination"]["platform"],
            "namespace": payload["destination"]["namespace"],
            "repository": payload["destination"]["repository"],
            "target_branch": payload["destination"]["target_branch"],
            "existing_object_number": (
                counterpart.get("object_number") if counterpart else None
            ),
        },
        "lifecycle_note": lifecycle_note,
        "idempotency_key": payload["provenance"]["idempotency_key"],
        "warnings": [
            "No provider API is called by this planner.",
            "Create/update operations are disabled; this output is a proposal only.",
            "Platform-native checks, approvals, review threads, and merge controls are not transferred.",
        ],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", required=True, type=Path, help="normalized operation JSON")
    args = parser.parse_args()
    try:
        payload = json.loads(args.input.read_text(encoding="utf-8"))
        plan = build_plan(payload)
    except (OSError, json.JSONDecodeError, ContractError) as exc:
        print(json.dumps({"ok": False, "error": str(exc)}, sort_keys=True), file=sys.stderr)
        return 2
    print(json.dumps(plan, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
