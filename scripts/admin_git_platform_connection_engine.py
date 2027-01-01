#!/usr/bin/env python3
"""Offline core for the Agnostic Admin Git-Platform Connection Engine.

This module deliberately contains no network client and no provider write path.
It normalizes caller-supplied observations, builds deterministic plans, and
fails closed for apply until a separately qualified adapter is integrated.
"""
from __future__ import annotations

import argparse
import copy
import hashlib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

SCHEMA_VERSION = "0.1.0"
ALLOWED_PATHS = frozenset({
    "rulesets.enforcement",
    "rulesets.bypass_actors",
    "branch_protection.enforce_admins",
    "branch_protection.required_status_checks",
    "branch_protection.required_pull_request_reviews",
    "branch_protection.restrictions",
})
IDENTITY_FIELDS = ("provider", "api_instance", "repository_id", "repository", "principal")


class EngineError(ValueError):
    """Invalid or unsafe engine input."""


def _canonical(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def digest(value: Any) -> str:
    return hashlib.sha256(_canonical(value).encode("utf-8")).hexdigest()


def _required_text(data: dict[str, Any], key: str) -> str:
    value = data.get(key)
    if not isinstance(value, str) or not value.strip():
        raise EngineError(f"{key} must be a non-empty string")
    return value.strip()


def normalize_snapshot(raw: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(raw, dict):
        raise EngineError("snapshot must be an object")
    provider = _required_text(raw, "provider").lower()
    if provider not in {"github", "gitlab"}:
        raise EngineError("unsupported provider")
    normalized = {key: _required_text(raw, key) for key in IDENTITY_FIELDS}
    normalized["provider"] = provider
    if not isinstance(raw.get("settings"), dict):
        raise EngineError("settings must be an object")
    if not isinstance(raw.get("permissions"), dict):
        raise EngineError("permissions must be an object")
    if raw.get("pagination_complete") is not True:
        raise EngineError("snapshot pagination must be explicitly complete")
    observed = _required_text(raw, "observed_at")
    try:
        parsed = datetime.fromisoformat(observed.replace("Z", "+00:00"))
    except ValueError as exc:
        raise EngineError("observed_at must be an ISO-8601 timestamp") from exc
    if parsed.tzinfo is None:
        raise EngineError("observed_at must include a timezone")
    normalized.update({
        "observed_at": parsed.astimezone(timezone.utc).isoformat().replace("+00:00", "Z"),
        "settings": copy.deepcopy(raw["settings"]),
        "permissions": copy.deepcopy(raw["permissions"]),
        "pagination_complete": True,
        "api_version": str(raw.get("api_version", "unknown")),
        "revision": raw.get("revision"),
    })
    normalized["snapshot_digest"] = digest(normalized)
    return normalized


def _flatten(value: Any, prefix: str = "") -> dict[str, Any]:
    if prefix in ALLOWED_PATHS or not isinstance(value, dict):
        return {prefix: value}
    result: dict[str, Any] = {}
    for key in sorted(value):
        if not isinstance(key, str) or not key:
            raise EngineError("desired-state object keys must be non-empty strings")
        path = f"{prefix}.{key}" if prefix else key
        if isinstance(value[key], dict):
            result.update(_flatten(value[key], path))
        else:
            result[path] = value[key]
    return result


def _get_path(value: dict[str, Any], path: str) -> Any:
    current: Any = value
    for segment in path.split("."):
        if not isinstance(current, dict) or segment not in current:
            return None
        current = current[segment]
    return current


def build_plan(snapshot: dict[str, Any], desired: dict[str, Any]) -> dict[str, Any]:
    normalized = normalize_snapshot(snapshot) if "snapshot_digest" not in snapshot else snapshot
    if not isinstance(desired, dict):
        raise EngineError("desired_state must be an object")
    flat = _flatten(desired)
    blocked = sorted(path for path in flat if path not in ALLOWED_PATHS)
    operations = []
    for path in sorted(flat):
        if path in ALLOWED_PATHS:
            before = _get_path(normalized["settings"], path)
            after = flat[path]
            if before != after:
                operations.append({
                    "operation_id": digest({"path": path, "before": before, "after": after})[:20],
                    "path": path,
                    "before": before,
                    "after": after,
                    "required_permission": "administration:write",
                    "mutation_class": "protected_mutation",
                })
    identity = {key: normalized[key] for key in IDENTITY_FIELDS}
    target_digest = digest(desired)
    plan = {
        "schema_version": SCHEMA_VERSION,
        "provider_identity": identity,
        "principal": normalized["principal"],
        "permission_evidence": copy.deepcopy(normalized["permissions"]),
        "current_snapshot_digest": normalized["snapshot_digest"],
        "target_state_digest": target_digest,
        "operations": operations,
        "blocked_paths": blocked,
        "status": "blocked" if blocked else ("no_change" if not operations else "planned"),
        "apply_enabled": False,
        "authorization_required": bool(operations),
        "plan_digest": None,
    }
    plan["plan_digest"] = digest({key: value for key, value in plan.items() if key != "plan_digest"})
    return plan


def validate_authorization(plan: dict[str, Any], authorization: dict[str, Any]) -> list[str]:
    errors = []
    if not isinstance(authorization, dict):
        return ["authorization must be an object"]
    expected = {
        "provider_identity": plan["provider_identity"],
        "principal": plan["principal"],
        "operation_ids": [item["operation_id"] for item in plan["operations"]],
        "current_snapshot_digest": plan["current_snapshot_digest"],
        "target_state_digest": plan["target_state_digest"],
        "plan_digest": plan["plan_digest"],
    }
    for key, value in expected.items():
        if authorization.get(key) != value:
            errors.append(f"authorization {key} mismatch")
    if plan.get("operations") and plan.get("permission_evidence", {}).get("administration") != "write":
        errors.append("provider permission evidence does not prove administration:write")
    expiry = authorization.get("expires_at")
    if not isinstance(expiry, str):
        errors.append("authorization expires_at is required")
    else:
        try:
            expires = datetime.fromisoformat(expiry.replace("Z", "+00:00"))
            if expires.tzinfo is None or expires <= datetime.now(timezone.utc):
                errors.append("authorization is expired or lacks timezone")
        except ValueError:
            errors.append("authorization expires_at must be ISO-8601")
    if authorization.get("decision") != "allow":
        errors.append("authorization decision is not allow")
    return errors


def run(mode: str, payload: dict[str, Any]) -> dict[str, Any]:
    if mode == "apply":
        return {
            "status": "blocked",
            "reason": "protected writes are disabled: no qualified provider adapter, permission proof, or live #1011 resolver is integrated",
            "side_effects": "none",
        }
    if mode == "discover":
        return {
            "status": "unavailable",
            "providers": {
                "github": {"adapter": "not_implemented", "read": "unavailable", "write": "disabled"},
                "gitlab": {"adapter": "not_implemented", "read": "unavailable", "write": "disabled"},
            },
            "side_effects": "none",
        }
    snapshot = normalize_snapshot(payload.get("snapshot", {}))
    if mode in {"audit", "verify"}:
        return {"status": "observed" if mode == "audit" else "unverified",
                "snapshot": snapshot, "side_effects": "read_only"}
    if mode == "plan":
        return build_plan(payload.get("snapshot", {}), payload.get("desired_state", {}))
    if mode == "validate":
        plan = build_plan(payload.get("snapshot", {}), payload.get("desired_state", {}))
        errors = list(plan["blocked_paths"])
        errors.extend(validate_authorization(plan, payload.get("authorization", {})))
        return {"status": "blocked" if errors else "valid_for_future_adapter_review",
                "errors": errors, "plan": plan, "apply_enabled": False, "side_effects": "none"}
    raise EngineError(f"unsupported mode: {mode}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", required=True, choices=("discover", "audit", "plan", "validate", "apply", "verify"))
    parser.add_argument("--input", help="JSON input file; stdin is used when omitted")
    args = parser.parse_args(argv)
    try:
        source = Path(args.input).read_text(encoding="utf-8") if args.input else sys.stdin.read()
        payload = json.loads(source or "{}")
        result = run(args.mode, payload)
        print(json.dumps(result, sort_keys=True, indent=2))
        return 0 if result.get("status") not in {"blocked", "unverified", "unavailable"} else 2
    except (EngineError, json.JSONDecodeError, OSError) as exc:
        print(json.dumps({"status": "error", "error": str(exc)}, sort_keys=True))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
