#!/usr/bin/env python3
"""Offline validator for platform account continuity and repository resilience policies."""

from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import datetime
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_MANIFEST = ROOT / "config" / "platform-account-continuity-resilience.example.json"
IDENTIFIER = re.compile(r"^[a-z][a-z0-9-]{0,62}$")
SERVICE_KINDS = {"repository", "ci", "deployment", "package_registry", "oauth", "webhook", "automation", "other"}
CRITICALITIES = {"critical", "high", "medium", "low"}


class PolicyError(ValueError):
    """Raised when a policy cannot be loaded or validated."""


def _unknown(obj: dict[str, Any], allowed: set[str], label: str, errors: list[str]) -> None:
    for key in sorted(set(obj) - allowed):
        errors.append(f"{label} contains unknown field: {key}")


def _timestamp(value: Any) -> bool:
    if not isinstance(value, str):
        return False
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        return "T" in value and parsed.tzinfo is not None
    except ValueError:
        return False


def validate_policy(data: Any) -> list[str]:
    errors: list[str] = []
    if not isinstance(data, dict):
        return ["manifest root must be an object"]
    _unknown(data, {"schema_version", "mode", "services", "recovery"}, "manifest", errors)
    if type(data.get("schema_version")) is not int or data.get("schema_version") != 1:
        errors.append("schema_version must be integer 1")
    if data.get("mode") != "declaration":
        errors.append("mode must be 'declaration'")

    services = data.get("services")
    if not isinstance(services, list) or not services:
        errors.append("services must be a non-empty array")
        services = []
    service_ids: set[str] = set()
    for index, service in enumerate(services):
        label = f"services[{index}]"
        if not isinstance(service, dict):
            errors.append(f"{label} must be an object")
            continue
        _unknown(service, {"id", "kind", "provider", "criticality", "dependencies"}, label, errors)
        service_id = service.get("id")
        if not isinstance(service_id, str) or not IDENTIFIER.fullmatch(service_id):
            errors.append(f"{label}.id must be a valid identifier")
        elif service_id in service_ids:
            errors.append(f"duplicate service id: {service_id}")
        else:
            service_ids.add(service_id)
        kind = service.get("kind")
        if not isinstance(kind, str) or kind not in SERVICE_KINDS:
            errors.append(f"{label}.kind is unsupported")
        provider = service.get("provider")
        if not isinstance(provider, str) or not provider.strip() or len(provider) > 128:
            errors.append(f"{label}.provider must be a non-empty string of at most 128 characters")
        criticality = service.get("criticality")
        if not isinstance(criticality, str) or criticality not in CRITICALITIES:
            errors.append(f"{label}.criticality is unsupported")
        dependencies = service.get("dependencies")
        if not isinstance(dependencies, list) or any(not isinstance(item, str) or not item.strip() for item in dependencies):
            errors.append(f"{label}.dependencies must be an array of non-empty strings")
        elif len(dependencies) != len(set(dependencies)):
            errors.append(f"{label}.dependencies must contain unique values")

    recovery = data.get("recovery")
    if not isinstance(recovery, list) or not recovery:
        errors.append("recovery must be a non-empty array")
        recovery = []
    recovery_ids: set[str] = set()
    for index, item in enumerate(recovery):
        label = f"recovery[{index}]"
        if not isinstance(item, dict):
            errors.append(f"{label} must be an object")
            continue
        _unknown(item, {"service_id", "independent_copy", "alternate_access", "backup_cadence_hours", "rpo_hours", "rto_hours", "last_verification"}, label, errors)
        service_id = item.get("service_id")
        if not isinstance(service_id, str) or service_id not in service_ids:
            errors.append(f"{label}.service_id must reference a declared service")
        elif service_id in recovery_ids:
            errors.append(f"duplicate recovery entry: {service_id}")
        else:
            recovery_ids.add(service_id)
        for field in ("independent_copy", "alternate_access"):
            if type(item.get(field)) is not bool:
                errors.append(f"{label}.{field} must be boolean")
        for field, minimum in (("backup_cadence_hours", 1), ("rpo_hours", 0), ("rto_hours", 1)):
            value = item.get(field)
            if type(value) is not int or not minimum <= value <= 8760:
                errors.append(f"{label}.{field} must be an integer from {minimum} to 8760")
        if not _timestamp(item.get("last_verification")):
            errors.append(f"{label}.last_verification must be an ISO-8601 date-time")

    missing = sorted(service_ids - recovery_ids)
    if missing:
        errors.append(f"services missing recovery declarations: {', '.join(missing)}")
    return errors


def load_policy(path: Path) -> dict[str, Any]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise PolicyError(f"cannot read {path}: {exc}") from exc
    errors = validate_policy(data)
    if errors:
        raise PolicyError("; ".join(errors))
    return data


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", nargs="?", type=Path, default=DEFAULT_MANIFEST)
    parser.add_argument("--json", action="store_true", help="emit a machine-readable result")
    args = parser.parse_args()
    try:
        policy = load_policy(args.manifest)
    except PolicyError as exc:
        result = {"valid": False, "status": "invalid", "errors": [str(exc)]}
        if args.json:
            print(json.dumps(result, sort_keys=True))
        else:
            print(f"platform-account-continuity: {exc}", file=sys.stderr)
        return 1
    result = {
        "valid": True,
        "status": "policy_valid_not_live_verified",
        "service_count": len(policy["services"]),
        "recovery_count": len(policy["recovery"]),
        "independent_copy_declarations": sum(item["independent_copy"] for item in policy["recovery"]),
        "alternate_access_declarations": sum(item["alternate_access"] for item in policy["recovery"]),
        "live_backups_verified": False,
        "alternate_access_verified": False,
        "provider_calls_performed": False,
        "writes_performed": False
    }
    if args.json:
        print(json.dumps(result, sort_keys=True))
    else:
        print(
            "platform-account-continuity: valid policy "
            f"({result['service_count']} services, {result['recovery_count']} recovery declarations); "
            "live backups and alternate access not verified"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
