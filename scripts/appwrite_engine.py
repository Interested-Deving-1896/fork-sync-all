#!/usr/bin/env python3
"""Offline Appwrite Engine configuration and capability-contract validator.

This first slice deliberately does not contact Appwrite, read credentials, deploy
services, or mutate projects. It validates a redacted configuration proposal.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any, Mapping
from urllib.parse import urlsplit

SCHEMA_VERSION = "1.0"
SERVICES = {
    "auth", "databases", "storage", "functions", "sites",
    "messaging", "realtime", "firewall", "mcp",
}
CAPABILITY_STATES = {"supported", "unsupported", "unknown", "unavailable"}
_SECRET_FIELD = re.compile(r"(api[_-]?key|token|secret|password|authorization|private[_-]?key)", re.I)
_CREDENTIAL_REF = re.compile(r"^(env|secret)[:/][A-Za-z0-9_.:/-]{1,180}$")


def _contains_secret(value: Any, path: str = "$") -> list[str]:
    """Find secret-like literal fields without echoing their values."""
    found: list[str] = []
    if isinstance(value, Mapping):
        for key, child in value.items():
            child_path = f"{path}.{key}"
            if _SECRET_FIELD.search(str(key)) and key != "credential_ref":
                found.append(child_path)
            else:
                found.extend(_contains_secret(child, child_path))
    elif isinstance(value, list):
        for index, child in enumerate(value):
            found.extend(_contains_secret(child, f"{path}[{index}]"))
    return found


def _valid_endpoint(endpoint: Any, target: str) -> bool:
    if not isinstance(endpoint, str) or not endpoint.strip():
        return False
    try:
        parsed = urlsplit(endpoint)
        if parsed.scheme not in {"https", "http"} or not parsed.hostname:
            return False
        if parsed.username is not None or parsed.password is not None:
            return False
        if parsed.query or parsed.fragment:
            return False
        if parsed.scheme == "https":
            return True
        host = parsed.hostname.lower()
        local = host in {"localhost", "127.0.0.1", "::1"} or host.endswith(".localhost")
        return target == "self_hosted" and local
    except ValueError:
        return False


def validate_config(config: Mapping[str, Any]) -> list[str]:
    errors: list[str] = []
    if not isinstance(config, Mapping):
        return ["configuration must be a JSON object"]
    if config.get("schema_version") != SCHEMA_VERSION:
        errors.append(f"schema_version must be {SCHEMA_VERSION}")
    if config.get("provider") != "appwrite":
        errors.append("provider must be appwrite")

    instance = config.get("instance")
    if not isinstance(instance, Mapping):
        errors.append("instance must be an object")
        instance = {}
    target = instance.get("target")
    if not isinstance(target, str) or target not in {"cloud", "self_hosted"}:
        errors.append("instance.target must be cloud or self_hosted")
    if not _valid_endpoint(instance.get("endpoint"), target):
        errors.append("instance.endpoint must be an absolute HTTPS URL without userinfo/query/fragment; HTTP is allowed only for loopback self-hosted endpoints")
    for field in ("server_version", "api_version"):
        value = instance.get(field)
        if value is not None and (not isinstance(value, str) or not value.strip() or len(value) > 80):
            errors.append(f"instance.{field} must be a non-empty string of at most 80 characters when supplied")

    auth = config.get("auth", {})
    if not isinstance(auth, Mapping):
        errors.append("auth must be an object")
        auth = {}
    mode = auth.get("mode", "none")
    if not isinstance(mode, str) or mode not in {"none", "api_key", "oauth"}:
        errors.append("auth.mode must be none, api_key, or oauth")
    credential_ref = auth.get("credential_ref")
    if credential_ref is not None and (
        not isinstance(credential_ref, str) or not _CREDENTIAL_REF.fullmatch(credential_ref)
    ):
        errors.append("auth.credential_ref must be an env:NAME or secret:REFERENCE identifier, never a credential value")
    if isinstance(mode, str) and mode in {"api_key", "oauth"} and credential_ref is None:
        errors.append("auth.credential_ref is required when auth.mode is api_key or oauth")
    scopes = auth.get("scopes", [])
    if not isinstance(scopes, list) or any(not isinstance(scope, str) or not scope.strip() for scope in scopes):
        errors.append("auth.scopes must be an array of non-empty strings")

    capabilities = config.get("capabilities", {})
    if not isinstance(capabilities, Mapping):
        errors.append("capabilities must be an object")
        capabilities = {}
    unknown_services = sorted(set(capabilities) - SERVICES)
    if unknown_services:
        errors.append("capabilities contains unknown service keys: " + ", ".join(unknown_services))
    for service, state in capabilities.items():
        if not isinstance(state, str) or state not in CAPABILITY_STATES:
            errors.append(f"capabilities.{service} must be one of: " + ", ".join(sorted(CAPABILITY_STATES)))

    execution = config.get("execution", {})
    if not isinstance(execution, Mapping):
        errors.append("execution must be an object")
        execution = {}
    if execution.get("network_accessed") is not False:
        errors.append("execution.network_accessed must be false for this offline validator")
    if execution.get("mutation_enabled") is not False:
        errors.append("execution.mutation_enabled must be false for this offline validator")

    for path in _contains_secret(config):
        errors.append(f"secret-like literal field is forbidden at {path}; use auth.credential_ref")
    return errors


def build_report(config: Mapping[str, Any]) -> dict[str, Any]:
    errors = validate_config(config)
    instance = config.get("instance", {}) if isinstance(config, Mapping) else {}
    capabilities = config.get("capabilities", {}) if isinstance(config, Mapping) else {}
    return {
        "schema_version": SCHEMA_VERSION,
        "engine": "appwrite",
        "validation": "invalid" if errors else "valid",
        "instance_target": instance.get("target") if isinstance(instance, Mapping) else None,
        "capability_states": dict(capabilities) if isinstance(capabilities, Mapping) else {},
        "read_only": True,
        "network_accessed": False,
        "mutation_enabled": False,
        "execution_performed": False,
        "errors": errors,
        "limitations": [
            "offline configuration validation only",
            "capability states are declarations, not provider-verified facts",
            "no Appwrite endpoint was contacted and no credential was loaded",
        ],
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("config", type=Path, help="Appwrite Engine configuration JSON")
    parser.add_argument("--output", type=Path, help="write validation report JSON")
    args = parser.parse_args(argv)
    try:
        config = json.loads(args.config.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        print(f"appwrite-engine: cannot read JSON configuration: {exc}", file=sys.stderr)
        return 2
    report = build_report(config)
    rendered = json.dumps(report, indent=2, sort_keys=True) + "\n"
    if args.output:
        args.output.write_text(rendered, encoding="utf-8")
    else:
        sys.stdout.write(rendered)
    return 0 if report["validation"] == "valid" else 1


if __name__ == "__main__":
    raise SystemExit(main())
