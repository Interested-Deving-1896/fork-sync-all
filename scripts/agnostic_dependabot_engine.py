#!/usr/bin/env python3
"""Offline, read-only dependency update planner for FSA.

This module consumes an already-collected inventory. It never calls a provider,
package registry, shell, package manager, or Dependabot runtime.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from collections import Counter
from pathlib import Path
from typing import Any

ENGINE_ID = "agnostic-dependabot"
PLAN_SCHEMA_VERSION = 1
OBSERVATION_STATES = {"ready", "unsupported", "inaccessible", "stale", "unknown", "not_applicable"}
SEVERITIES = {"critical", "high", "moderate", "low", "unknown"}
UPDATE_RANK = {"patch": 1, "minor": 2, "major": 3}
SEMVER_RE = re.compile(r"^(?:v)?(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)$")


class InputError(ValueError):
    """Raised when an inventory or policy document violates the input contract."""


def _required_text(value: Any, field: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise InputError(f"{field} must be a non-empty string")
    return value.strip()


def _semver(value: Any, field: str) -> tuple[int, int, int]:
    text = _required_text(value, field)
    match = SEMVER_RE.fullmatch(text)
    if not match:
        raise InputError(f"{field} must be a stable semantic version (MAJOR.MINOR.PATCH)")
    return tuple(int(part) for part in match.groups())


def validate_inventory(inventory: Any) -> dict[str, Any]:
    if not isinstance(inventory, dict) or inventory.get("schema_version") != 1:
        raise InputError("inventory schema_version must be 1")
    _required_text(inventory.get("provider"), "inventory.provider")
    revision = _required_text(inventory.get("source_revision"), "inventory.source_revision")
    if not re.fullmatch(r"[0-9a-fA-F]{40}|[0-9a-fA-F]{64}", revision):
        raise InputError("inventory.source_revision must be a 40- or 64-character commit digest")
    dependencies = inventory.get("dependencies")
    if not isinstance(dependencies, list):
        raise InputError("inventory.dependencies must be an array")
    seen: set[str] = set()
    for index, dep in enumerate(dependencies):
        prefix = f"inventory.dependencies[{index}]"
        if not isinstance(dep, dict):
            raise InputError(f"{prefix} must be an object")
        dep_id = _required_text(dep.get("id"), f"{prefix}.id")
        if dep_id in seen:
            raise InputError(f"duplicate dependency id: {dep_id}")
        seen.add(dep_id)
        for key in ("ecosystem", "name", "current_version", "scope"):
            _required_text(dep.get(key), f"{prefix}.{key}")
        if not isinstance(dep.get("direct"), bool):
            raise InputError(f"{prefix}.direct must be boolean")
        state = dep.get("observation_status")
        if state not in OBSERVATION_STATES:
            raise InputError(f"{prefix}.observation_status is invalid")
        advisories = dep.get("security_advisories", [])
        if not isinstance(advisories, list):
            raise InputError(f"{prefix}.security_advisories must be an array")
        for a_index, advisory in enumerate(advisories):
            if not isinstance(advisory, dict):
                raise InputError(f"{prefix}.security_advisories[{a_index}] must be an object")
            _required_text(advisory.get("id"), f"{prefix}.security_advisories[{a_index}].id")
            if advisory.get("severity") not in SEVERITIES:
                raise InputError(f"{prefix}.security_advisories[{a_index}].severity is invalid")
            if advisory.get("fixed_version") is not None:
                _semver(advisory["fixed_version"], f"{prefix}.security_advisories[{a_index}].fixed_version")
    return inventory


def validate_policy(policy: Any) -> dict[str, Any]:
    if policy is None:
        policy = {}
    if not isinstance(policy, dict):
        raise InputError("policy must be an object")
    maximum = policy.get("max_routine_update", "patch")
    if maximum not in {"none", "patch", "minor", "major"}:
        raise InputError("policy.max_routine_update must be none, patch, minor, or major")
    for key in ("allow_ecosystems", "ignore_ids"):
        values = policy.get(key, [])
        if not isinstance(values, list) or any(not isinstance(v, str) or not v.strip() for v in values):
            raise InputError(f"policy.{key} must be an array of non-empty strings")
    if "allow_security_updates" in policy and not isinstance(policy["allow_security_updates"], bool):
        raise InputError("policy.allow_security_updates must be boolean")
    return {
        "allow_ecosystems": sorted(set(policy.get("allow_ecosystems", []))),
        "ignore_ids": sorted(set(policy.get("ignore_ids", []))),
        "max_routine_update": maximum,
        "allow_security_updates": policy.get("allow_security_updates", True),
    }


def _update_type(current: tuple[int, int, int], target: tuple[int, int, int]) -> str:
    if target <= current:
        return "no_upgrade"
    if target[0] != current[0]:
        return "major"
    if target[1] != current[1]:
        return "minor"
    return "patch"


def build_plan(inventory: Any, policy: Any = None) -> dict[str, Any]:
    """Return a deterministic plan; no dependency or provider writes are possible."""
    source = validate_inventory(inventory)
    rules = validate_policy(policy)
    outcomes: list[dict[str, Any]] = []

    for dep in sorted(source["dependencies"], key=lambda item: item["id"]):
        dep_id = dep["id"]
        state = dep["observation_status"]
        result: dict[str, Any] = {
            "dependency_id": dep_id,
            "ecosystem": dep["ecosystem"],
            "name": dep["name"],
            "current_version": dep["current_version"],
            "direct": dep["direct"],
            "scope": dep["scope"],
            "status": "blocked",
            "reason": None,
            "update_class": None,
            "target_version": None,
            "security_advisories": sorted(
                ({"id": item["id"], "severity": item["severity"]} for item in dep.get("security_advisories", [])),
                key=lambda item: (item["id"], item["severity"]),
            ),
        }

        if dep_id in rules["ignore_ids"]:
            result.update(status="ignored", reason="ignored_by_policy")
        elif rules["allow_ecosystems"] and dep["ecosystem"] not in rules["allow_ecosystems"]:
            result.update(status="unsupported", reason="ecosystem_not_allowlisted")
        elif state != "ready":
            result.update(status="unsupported" if state in {"unsupported", "not_applicable"} else "blocked",
                          reason=f"observation_{state}")
        else:
            current = _semver(dep["current_version"], f"{dep_id}.current_version")
            advisories = dep.get("security_advisories", [])
            if advisories:
                fixed = [
                    item["fixed_version"] for item in advisories
                    if item.get("fixed_version") is not None
                ]
                if not rules["allow_security_updates"]:
                    result.update(status="blocked", reason="security_updates_disabled")
                elif any(item["severity"] == "unknown" for item in advisories):
                    result.update(status="blocked", reason="security_severity_unknown")
                elif len(fixed) != len(advisories):
                    result.update(status="blocked", reason="security_fix_version_unavailable")
                else:
                    fixed_target = max((_semver(value, "fixed_version"), value) for value in fixed)
                    if fixed_target[0] <= current:
                        result.update(status="blocked", reason="security_fix_not_an_upgrade")
                    else:
                        result.update(status="proposed", reason="security_remediation",
                                      update_class="security", target_version=fixed_target[1])
            else:
                if not isinstance(dep.get("latest_version"), str) or not dep["latest_version"].strip():
                    result.update(status="blocked", reason="latest_version_missing")
                    outcomes.append(result)
                    continue
                target_text = _required_text(dep["latest_version"], f"{dep_id}.latest_version")
                target = _semver(target_text, f"{dep_id}.latest_version")
                kind = _update_type(current, target)
                if kind == "no_upgrade":
                    result.update(status="current" if target == current else "blocked",
                                  reason="already_current" if target == current else "downgrade_rejected")
                elif rules["max_routine_update"] == "none" or UPDATE_RANK[kind] > UPDATE_RANK.get(rules["max_routine_update"], 0):
                    result.update(status="blocked", reason=f"{kind}_update_not_allowed")
                else:
                    result.update(status="proposed", reason="routine_update",
                                  update_class=kind, target_version=target_text)
        outcomes.append(result)

    counts = dict(sorted(Counter(item["status"] for item in outcomes).items()))
    plan: dict[str, Any] = {
        "schema_version": PLAN_SCHEMA_VERSION,
        "engine_id": ENGINE_ID,
        "source": {"provider": source["provider"], "revision": source["source_revision"]},
        "execution": {"mode": "offline_plan_only", "provider_mutations": False,
                      "dependabot_core_invoked": False, "pull_requests_created": False},
        "policy": rules,
        "results": outcomes,
        "counts": counts,
    }
    canonical = json.dumps(plan, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    plan["plan_sha256"] = hashlib.sha256(canonical).hexdigest()
    return plan


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--inventory", required=True, help="Path to a JSON inventory snapshot")
    parser.add_argument("--policy", help="Optional JSON policy document")
    parser.add_argument("--output", help="Write plan JSON to this path; stdout if omitted")
    args = parser.parse_args(argv)
    try:
        inventory = json.loads(Path(args.inventory).read_text(encoding="utf-8"))
        policy = json.loads(Path(args.policy).read_text(encoding="utf-8")) if args.policy else {}
        plan = build_plan(inventory, policy)
    except (OSError, json.JSONDecodeError, InputError) as exc:
        print(f"dependabot-plan: {exc}", file=sys.stderr)
        return 2
    rendered = json.dumps(plan, indent=2, sort_keys=True) + "\n"
    if args.output:
        Path(args.output).write_text(rendered, encoding="utf-8")
    else:
        sys.stdout.write(rendered)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
