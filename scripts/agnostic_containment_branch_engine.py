"""Offline planner for explicitly authorized FSA containment branches.

This module validates a caller-supplied containment request and emits a
deterministic plan. It does not verify authorization with a provider and does
not create branches, commits, pull requests, or any other external side effect.
"""
from __future__ import annotations

import hashlib
import json
import re
import sys
from typing import Any

SCHEMA_VERSION = "1.0"
_SHA_RE = re.compile(r"^(?:[0-9a-f]{40}|[0-9a-f]{64})$")
_BRANCH_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._/-]{0,199}$")
_ALLOWED_ACTIONS = {
    "add_file",
    "update_file",
    "delete_file",
    "forward_revert",
    "offline_validation",
}
_FORBIDDEN_CAPABILITIES = (
    "merge",
    "approve",
    "dispatch",
    "rerun",
    "cancel",
    "deploy",
    "publish",
    "release",
    "credential_write",
    "settings_write",
    "provider_write",
    "mirror_propagation",
)


def _require_string(value: Any, field: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field} must be a non-empty string")
    return value.strip()


def _safe_path(value: Any) -> str:
    path = _require_string(value, "path")
    if path.startswith("/") or "\\" in path:
        raise ValueError("path must be a repository-relative POSIX path")
    parts = path.split("/")
    if any(part in ("", ".", "..") for part in parts) or parts[0] == ".git":
        raise ValueError("path contains an unsafe path component")
    return path


def _canonical_digest(value: dict[str, Any]) -> str:
    encoded = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return "sha256:" + hashlib.sha256(encoded.encode("utf-8")).hexdigest()


def build_plan(request: dict[str, Any]) -> dict[str, Any]:
    """Validate and normalize one proposed containment-branch plan."""
    if not isinstance(request, dict):
        raise ValueError("request must be an object")

    required = ("plan_id", "repository", "base_branch", "base_sha",
                "branch_name", "authorization", "allowed_paths", "changes")
    for field in required:
        if field not in request:
            raise ValueError(f"missing required field: {field}")

    plan_id = _require_string(request["plan_id"], "plan_id")
    repository = _require_string(request["repository"], "repository")
    base_branch = _require_string(request["base_branch"], "base_branch")
    base_sha = _require_string(request["base_sha"], "base_sha").lower()
    branch_name = _require_string(request["branch_name"], "branch_name")

    if not _SHA_RE.fullmatch(base_sha):
        raise ValueError("base_sha must be a full 40- or 64-character Git object ID")
    if not _BRANCH_RE.fullmatch(branch_name) or branch_name.endswith(("/", ".")):
        raise ValueError("branch_name is not a safe branch identifier")
    if ".." in branch_name or "//" in branch_name or "@{" in branch_name:
        raise ValueError("branch_name contains a forbidden Git ref sequence")
    if branch_name == base_branch:
        raise ValueError("containment branch must differ from base branch")

    authorization = request["authorization"]
    if not isinstance(authorization, dict):
        raise ValueError("authorization must be an object")
    authorization_ref = _require_string(authorization.get("reference"), "authorization.reference")
    authorization_scope = authorization.get("scope")
    if not isinstance(authorization_scope, list) or not authorization_scope:
        raise ValueError("authorization.scope must be a non-empty list")
    scope = sorted({_require_string(item, "authorization.scope[]") for item in authorization_scope})
    if authorization.get("decision") != "authorized":
        raise ValueError("authorization decision is not explicitly authorized")

    allowed_paths_raw = request["allowed_paths"]
    if not isinstance(allowed_paths_raw, list) or not allowed_paths_raw:
        raise ValueError("allowed_paths must be a non-empty list")
    allowed_paths = sorted({_safe_path(item) for item in allowed_paths_raw})

    changes_raw = request["changes"]
    if not isinstance(changes_raw, list) or not changes_raw:
        raise ValueError("changes must be a non-empty list")
    changes = []
    seen_paths = set()
    for item in changes_raw:
        if not isinstance(item, dict):
            raise ValueError("each change must be an object")
        path = _safe_path(item.get("path"))
        action = _require_string(item.get("action"), "change.action")
        reason = _require_string(item.get("reason"), "change.reason")
        if path not in allowed_paths:
            raise ValueError(f"change path is outside the authorized allowlist: {path}")
        if path in seen_paths:
            raise ValueError(f"duplicate change path: {path}")
        if action not in _ALLOWED_ACTIONS:
            raise ValueError(f"unsupported change action: {action}")
        seen_paths.add(path)
        changes.append({"path": path, "action": action, "reason": reason})
    changes.sort(key=lambda item: item["path"])

    capabilities = request.get("capabilities", {})
    if not isinstance(capabilities, dict):
        raise ValueError("capabilities must be an object")
    unknown = sorted(set(capabilities) - set(_FORBIDDEN_CAPABILITIES))
    if unknown:
        raise ValueError("unknown capability flags: " + ", ".join(unknown))
    enabled = [name for name in _FORBIDDEN_CAPABILITIES if capabilities.get(name) is True]
    if enabled:
        raise ValueError("forbidden capabilities must remain disabled: " + ", ".join(enabled))

    plan = {
        "schema_version": SCHEMA_VERSION,
        "plan_id": plan_id,
        "repository": repository,
        "base_branch": base_branch,
        "base_sha": base_sha,
        "branch_name": branch_name,
        "authorization_reference": authorization_ref,
        "authorization_scope": scope,
        "authorization_verified": False,
        "authorization_verification_required": True,
        "allowed_paths": allowed_paths,
        "changes": changes,
        "capabilities": {name: False for name in _FORBIDDEN_CAPABILITIES},
        "branch_creation_enabled": False,
        "commit_creation_enabled": False,
        "pull_request_creation_enabled": False,
        "provider_access_enabled": False,
        "side_effects_enabled": False,
        "read_only": True,
    }
    plan["plan_digest"] = _canonical_digest(plan)
    return plan


def main() -> int:
    try:
        request = json.load(sys.stdin)
        print(json.dumps(build_plan(request), sort_keys=True, indent=2))
        return 0
    except (ValueError, TypeError, json.JSONDecodeError) as exc:
        print(json.dumps({"status": "rejected", "reason": str(exc)}, sort_keys=True))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
