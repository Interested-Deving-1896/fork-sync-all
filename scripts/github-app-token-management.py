#!/usr/bin/env python3
"""Plan GitHub App permission changes from read-only snapshots; never apply them.

The planner is offline and deterministic. It accepts metadata and opaque
credential references only. It has no provider client, token minting path, or
mutation implementation.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

REF = re.compile(r"^(?:ref:[A-Za-z0-9][A-Za-z0-9._:/-]{0,127}|secret://[A-Za-z0-9][A-Za-z0-9._/-]{0,127})$")
NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,99}$")
LEVELS = {"none", "read", "write"}
FLAGS = ("oauth", "device_flow", "webhook")


class PlanError(ValueError):
    pass


def read_json(path: Path) -> dict[str, Any]:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise PlanError(f"cannot read valid JSON from {path}") from exc
    if not isinstance(value, dict):
        raise PlanError("input document must be a JSON object")
    return value


def validate(document: dict[str, Any], label: str) -> None:
    required = {"schema_version", "app_id", "installation_id", "account",
                "repository_selection", "repositories", "permissions", "events",
                "features", "credential_refs"}
    if document.get("schema_version") != "1.0":
        raise PlanError(f"{label}: schema_version must be '1.0'")
    missing = required - document.keys()
    if missing:
        raise PlanError(f"{label}: missing required fields: {', '.join(sorted(missing))}")
    for field in ("app_id", "installation_id"):
        if not isinstance(document[field], int) or isinstance(document[field], bool) or document[field] <= 0:
            raise PlanError(f"{label}: {field} must be a positive integer")
    if not isinstance(document["account"], str) or not document["account"].strip():
        raise PlanError(f"{label}: account must be a non-empty string")
    if not isinstance(document["repository_selection"], str) or document["repository_selection"] not in {"selected", "all"}:
        raise PlanError(f"{label}: repository_selection must be selected or all")
    repos = document["repositories"]
    if not isinstance(repos, list) or any(not isinstance(x, str) or not NAME.fullmatch(x) for x in repos):
        raise PlanError(f"{label}: repositories must contain repository names only")
    if len(repos) != len(set(repos)):
        raise PlanError(f"{label}: repositories must not contain duplicates")
    perms = document["permissions"]
    if not isinstance(perms, dict):
        raise PlanError(f"{label}: permissions must be an object")
    for key, level in perms.items():
        if not isinstance(key, str) or not NAME.fullmatch(key) or not isinstance(level, str) or level not in LEVELS:
            raise PlanError(f"{label}: invalid permission name or level")
    if not isinstance(document["events"], list) or any(not isinstance(x, str) or not NAME.fullmatch(x) for x in document["events"]):
        raise PlanError(f"{label}: events must contain event names only")
    if len(document["events"]) != len(set(document["events"])):
        raise PlanError(f"{label}: events must not contain duplicates")
    features = document["features"]
    if not isinstance(features, dict) or set(features) != set(FLAGS) or any(not isinstance(features[x], bool) for x in FLAGS):
        raise PlanError(f"{label}: features must define boolean oauth, device_flow and webhook")
    refs = document["credential_refs"]
    if not isinstance(refs, list):
        raise PlanError(f"{label}: credential_refs must be an array")
    for item in refs:
        if not isinstance(item, dict) or set(item) != {"credential_ref", "kind", "status"}:
            raise PlanError(f"{label}: credential_refs accept reference metadata only")
        if not isinstance(item["credential_ref"], str) or not REF.fullmatch(item["credential_ref"]):
            raise PlanError(f"{label}: invalid opaque credential reference")
        if not isinstance(item["kind"], str) or item["kind"] not in {"app_private_key", "installation_token", "oauth_token", "webhook_secret", "unknown"}:
            raise PlanError(f"{label}: invalid credential kind")
        if not isinstance(item["status"], str) or item["status"] not in {"present", "missing", "unknown", "expired"}:
            raise PlanError(f"{label}: invalid credential status")


def operation(kind: str, target: str, before: Any, after: Any, risk: str) -> dict[str, Any]:
    return {
        "kind": kind, "target": target, "before": before, "after": after,
        "risk": risk, "requires_owner_approval": True, "execution_enabled": False,
    }


def build_plan(current: dict[str, Any], desired: dict[str, Any]) -> dict[str, Any]:
    validate(current, "current")
    validate(desired, "desired")
    for key in ("app_id", "installation_id", "account"):
        if current[key] != desired[key]:
            raise PlanError(f"current and desired {key} must identify the same App installation")

    changes: list[dict[str, Any]] = []
    old, new = current["permissions"], desired["permissions"]
    for name in sorted(set(old) | set(new)):
        before, after = old.get(name, "unknown"), new.get(name, "none")
        if before != after:
            risk = "high" if after == "write" or before == "write" else "medium"
            changes.append(operation("permission", name, before, after, risk))

    if current["repository_selection"] != desired["repository_selection"]:
        changes.append(operation("repository_selection", "installation",
                                 current["repository_selection"], desired["repository_selection"], "high"))
    old_repos, new_repos = set(current["repositories"]), set(desired["repositories"])
    for name in sorted(old_repos - new_repos):
        changes.append(operation("repository_access", name, "selected", "removed", "high"))
    for name in sorted(new_repos - old_repos):
        changes.append(operation("repository_access", name, "not_selected", "selected", "high"))

    for event in sorted(set(current["events"]) | set(desired["events"])):
        before, after = event in current["events"], event in desired["events"]
        if before != after:
            changes.append(operation("webhook_event", event, before, after, "medium"))

    for feature in FLAGS:
        before, after = current["features"][feature], desired["features"][feature]
        if before != after:
            changes.append(operation("app_feature", feature, before, after, "medium"))

    old_refs = {x["credential_ref"]: (x["kind"], x["status"]) for x in current["credential_refs"]}
    new_refs = {x["credential_ref"]: (x["kind"], x["status"]) for x in desired["credential_refs"]}
    for ref in sorted(set(old_refs) | set(new_refs)):
        before, after = old_refs.get(ref), new_refs.get(ref)
        if before != after:
            changes.append(operation("credential_reference_metadata", ref, before, after, "high"))

    changes.sort(key=lambda x: (x["kind"], x["target"]))
    return {
        "schema_version": "1.0",
        "mode": "dry-run",
        "app_id": current["app_id"],
        "installation_id": current["installation_id"],
        "account": current["account"],
        "change_count": len(changes),
        "changes": changes,
        "summary": {
            "permission_changes": sum(x["kind"] == "permission" for x in changes),
            "high_risk_changes": sum(x["risk"] == "high" for x in changes),
            "write_permission_grants": sum(x["kind"] == "permission" and x["after"] == "write" for x in changes),
        },
        "execution_enabled": False,
        "authorization_required": True,
        "limitations": [
            "This plan is based only on supplied snapshots; it does not verify live GitHub state.",
            "App permission changes require App-owner authority; installation repository selection uses a separate authority.",
            "No token is minted, revoked, rotated, displayed, or transmitted.",
            "No permission, event, feature, or repository-access change is applied.",
        ],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--current", required=True, type=Path, help="read-only current-state JSON snapshot")
    parser.add_argument("--desired", required=True, type=Path, help="desired-state policy JSON")
    parser.add_argument("--output", type=Path, help="write plan JSON to this path (stdout by default)")
    parser.add_argument("--apply", action="store_true", help="reserved; currently rejected")
    args = parser.parse_args()
    if args.apply:
        print("error: apply mode is not implemented; this engine is dry-run only", file=sys.stderr)
        return 2
    try:
        plan = build_plan(read_json(args.current), read_json(args.desired))
    except PlanError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    rendered = json.dumps(plan, indent=2, sort_keys=True) + "\n"
    if args.output:
        args.output.write_text(rendered, encoding="utf-8")
    else:
        sys.stdout.write(rendered)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
