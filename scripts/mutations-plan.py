#!/usr/bin/env python3
"""Build deterministic, read-only FSA mutation plans. Never performs provider writes."""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[1]
SCHEMA_PATH = REPO_ROOT / "schema" / "mutation-request.schema.json"
SECRET_KEYS = {
    "token", "password", "secret", "private_key", "access_token",
    "refresh_token", "api_key", "client_secret", "authorization",
}


def _nonempty(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _scan_secrets(value: Any, path: str = "$") -> list[str]:
    errors: list[str] = []
    if isinstance(value, dict):
        for key, child in value.items():
            if str(key).lower() in SECRET_KEYS:
                errors.append(f"{path}.{key}: raw credentials are forbidden; use protected credential references outside the request")
            errors.extend(_scan_secrets(child, f"{path}.{key}"))
    elif isinstance(value, list):
        for index, child in enumerate(value):
            errors.extend(_scan_secrets(child, f"{path}[{index}]"))
    return errors


def validate_request(data: Any) -> list[str]:
    errors: list[str] = []
    if not isinstance(data, dict):
        return ["request root must be a JSON object"]
    try:
        schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        return [f"cannot load mutation request schema: {exc}"]

    for field in schema["required"]:
        if field not in data:
            errors.append(f"missing required field '{field}'")
    if data.get("schema_version") != "1.0":
        errors.append("schema_version must be '1.0'")
    for field, maximum in (("operation_id", 128), ("correlation_id", 128),
                           ("requester", 256), ("owner_engine", 128),
                           ("provider", 64), ("operation", 128)):
        value = data.get(field)
        if not _nonempty(value) or len(value) > maximum:
            errors.append(f"{field} must be a non-empty string of at most {maximum} characters")
    key = data.get("idempotency_key")
    if not _nonempty(key) or len(key) < 16 or len(key) > 256:
        errors.append("idempotency_key must contain 16 to 256 characters")
    targets = data.get("targets")
    if not isinstance(targets, list) or not targets or len(targets) > 100:
        errors.append("targets must be a non-empty array of at most 100 exact targets")
    else:
        for index, target in enumerate(targets):
            if not isinstance(target, dict):
                errors.append(f"targets[{index}] must be an object")
            elif not _nonempty(target.get("kind")) or not _nonempty(target.get("id")):
                errors.append(f"targets[{index}] must include non-empty kind and id")
    if not isinstance(data.get("inputs"), dict):
        errors.append("inputs must be an object")
    if data.get("dry_run") is not True:
        errors.append("only dry_run=true is accepted; this planner has no execution mode")
    errors.extend(_scan_secrets(data))
    return errors


def build_plan(request: dict[str, Any]) -> dict[str, Any]:
    """Return a stable plan digest; no network, credentials, plugins, or writer calls."""
    canonical = json.dumps(request, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    digest = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
    return {
        "schema_version": "1.0",
        "operation_id": request["operation_id"],
        "idempotency_key": request["idempotency_key"],
        "correlation_id": request["correlation_id"],
        "requester": request["requester"],
        "owner_engine": request["owner_engine"],
        "provider": request["provider"],
        "operation": request["operation"],
        "targets": request["targets"],
        "inputs": request["inputs"],
        "request_digest": f"sha256:{digest}",
        "plan_digest": f"sha256:{digest}",
        "status": "planned",
        "dry_run": True,
        "execution_enabled": False,
        "authorization": {"authority": "issue-1011-global-authorization-gate", "status": "not_requested"},
        "side_effects": {"provider_writes": False, "credential_access": False, "network_access": False},
        "verification": {"status": "not_run", "required": True},
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("request", help="Path to a mutation request JSON document")
    parser.add_argument("--output", help="Optional path for the inert plan JSON")
    args = parser.parse_args()
    try:
        request = json.loads(Path(args.request).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        print(f"mutations-plan: cannot read request: {exc}", file=sys.stderr)
        return 2
    errors = validate_request(request)
    if errors:
        print(f"mutations-plan: rejected ({len(errors)} validation error(s))", file=sys.stderr)
        for error in errors:
            print(f"  - {error}", file=sys.stderr)
        return 1
    rendered = json.dumps(build_plan(request), indent=2, sort_keys=True) + "\n"
    try:
        if args.output:
            Path(args.output).write_text(rendered, encoding="utf-8")
        else:
            sys.stdout.write(rendered)
    except OSError as exc:
        print(f"mutations-plan: cannot write plan: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
