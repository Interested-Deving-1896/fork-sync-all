#!/usr/bin/env python3
"""Offline, deterministic qualification of Git-platform dispatch capability.

This module inspects supplied evidence only. It never contacts a provider, reads
credentials, grants authorization, or dispatches a workflow/pipeline.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

PROVIDERS = {"github", "gitlab", "gitea", "forgejo", "codeberg"}
SECRET_KEY = re.compile(r"(token|secret|password|private.?key|authorization.?header|credential.?value)", re.I)
OPAQUE_ID = re.compile(r"^[A-Za-z][A-Za-z0-9._:/#-]{2,127}$", re.ASCII)
GIT_OBJECT_ID = re.compile(r"^(?:[0-9a-f]{40}|[0-9a-f]{64})$", re.I)


class QualificationError(ValueError):
    pass


def _aware_time(value: Any, field: str) -> datetime:
    if not isinstance(value, str) or not value:
        raise QualificationError(f"{field} must be an ISO-8601 timestamp")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise QualificationError(f"{field} must be an ISO-8601 timestamp") from exc
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise QualificationError(f"{field} must include a timezone")
    return parsed.astimezone(timezone.utc)


def _reject_secret_material(value: Any, path: str = "$") -> None:
    if isinstance(value, dict):
        for key, child in value.items():
            if SECRET_KEY.search(str(key)):
                raise QualificationError(f"credential-bearing field is forbidden at {path}.{key}")
            _reject_secret_material(child, f"{path}.{key}")
    elif isinstance(value, list):
        for index, child in enumerate(value):
            _reject_secret_material(child, f"{path}[{index}]")


def _obj(parent: dict, key: str) -> dict:
    value = parent.get(key)
    if not isinstance(value, dict):
        raise QualificationError(f"{key} must be an object")
    return value


def _true(obj: dict, key: str) -> bool:
    return obj.get(key) is True


def qualify(payload: Any) -> dict:
    if not isinstance(payload, dict):
        raise QualificationError("input must be a JSON object")
    _reject_secret_material(payload)
    if isinstance(payload.get("schema_version"), bool) or payload.get("schema_version") != 1:
        raise QualificationError("schema_version must be 1")

    provider = payload.get("provider")
    if not isinstance(provider, str) or provider not in PROVIDERS:
        raise QualificationError("provider is unsupported or missing")
    target = _obj(payload, "target")
    for key in ("instance", "repository", "workflow", "ref"):
        if not isinstance(target.get(key), str) or not target[key].strip():
            raise QualificationError(f"target.{key} is required")
    resolved_sha = target.get("resolved_sha")
    if not isinstance(resolved_sha, str) or not GIT_OBJECT_ID.fullmatch(resolved_sha):
        raise QualificationError("target.resolved_sha must be an exact 40- or 64-character Git object ID")

    observed = _aware_time(payload.get("observed_at"), "observed_at")
    evaluated = _aware_time(payload.get("evaluation_time"), "evaluation_time")
    policy = _obj(payload, "policy")
    max_age = policy.get("max_age_seconds", 900)
    if isinstance(max_age, bool) or not isinstance(max_age, int) or not 1 <= max_age <= 86400:
        raise QualificationError("policy.max_age_seconds must be an integer from 1 to 86400")
    age = (evaluated - observed).total_seconds()
    fresh = 0 <= age <= max_age

    connection = _obj(payload, "connection")
    authentication = _obj(payload, "authentication")
    endpoint = _obj(payload, "endpoint")
    permissions = _obj(payload, "permissions")
    caller = _obj(payload, "caller_surface")
    workflow = _obj(payload, "workflow_capability")
    provenance = authentication.get("credential_provenance")
    principal = authentication.get("principal")
    auth_identity_valid = (
        isinstance(principal, str) and bool(principal.strip())
        and isinstance(provenance, str) and OPAQUE_ID.fullmatch(provenance) is not None
    )

    checks = {
        "evidence_fresh": fresh,
        "connection_configured": _true(connection, "configured"),
        "adapter_available": _true(connection, "adapter_available"),
        "authentication_established": _true(authentication, "authenticated") and auth_identity_valid,
        "provider_api_reachable": _true(endpoint, "reachable"),
        "discovery_permission": _true(permissions, "discover"),
        "dispatch_permission": _true(permissions, "dispatch"),
        "run_lookup_permission": _true(permissions, "run_lookup"),
        "caller_dispatch_operation_exposed": _true(caller, "dispatch_operation_exposed"),
        "workflow_dispatch_supported": (
            _true(workflow, "dispatch_supported")
            and _true(workflow, "input_schema_verified")
            and isinstance(workflow.get("event"), str)
            and bool(workflow["event"].strip())
        ),
        "protected_policy_controls_verified": (
            not _true(workflow, "protected_environment")
            or _true(workflow, "provider_controls_verified")
        ),
    }
    failed = [name for name, passed in checks.items() if not passed]
    capable = not failed
    return {
        "schema_version": 1,
        "provider": provider,
        "target": {key: target[key] for key in ("instance", "repository", "workflow", "ref", "resolved_sha")},
        "evidence": {
            "observed_at": observed.isoformat().replace("+00:00", "Z"),
            "evaluation_time": evaluated.isoformat().replace("+00:00", "Z"),
            "age_seconds": age,
            "max_age_seconds": max_age,
        },
        "checks": checks,
        "failed_checks": failed,
        "qualification": "qualified" if capable else ("inconclusive" if not fresh else "not_qualified"),
        "provider_dispatch_capable": capable,
        "execution_authorized": False,
        "dispatch_executed": False,
        "note": "Capability qualification is not an authorization decision and does not expose a dispatch operation.",
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", nargs="?", default="-", help="JSON input path or - for stdin")
    args = parser.parse_args()
    try:
        raw = sys.stdin.read() if args.input == "-" else Path(args.input).read_text(encoding="utf-8")
        result = qualify(json.loads(raw))
    except (OSError, json.JSONDecodeError, QualificationError) as exc:
        print(json.dumps({"qualification": "invalid", "error": str(exc)}, sort_keys=True))
        return 2
    print(json.dumps(result, sort_keys=True, separators=(",", ":")))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
