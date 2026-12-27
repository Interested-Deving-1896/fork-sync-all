#!/usr/bin/env python3
"""Fail-closed validation for FSA vendor provider registry and ownership policies."""
from __future__ import annotations
import argparse
import json
import re
import sys
from pathlib import Path

ID = re.compile(r"^[a-z0-9][a-z0-9._-]{1,63}$")
PROVIDER_TYPES = {"git", "package_registry", "artifact_store", "ota_catalog", "api"}
CAPABILITIES = {"discover", "read", "export", "import", "serve_metadata", "serve_artifacts"}
DIRECTIONS = {"to_vendor", "from_vendor", "serve_as_vendor"}
AUTHORITIES = {"fsa_canonical", "external_provider", "consumer_contract"}
CONFLICTS = {"reject", "manual_review"}
SECRET_KEYS = {"token", "password", "secret", "private_key", "access_token", "api_key"}

def load(path):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8")), None
    except (OSError, json.JSONDecodeError) as exc:
        return None, str(exc)

def scan_secrets(value, path="$"):
    errors = []
    if isinstance(value, dict):
        for key, child in value.items():
            if key.lower() in SECRET_KEYS:
                errors.append(f"{path}.{key}: raw credentials are forbidden")
            errors.extend(scan_secrets(child, f"{path}.{key}"))
    elif isinstance(value, list):
        for i, child in enumerate(value):
            errors.extend(scan_secrets(child, f"{path}[{i}]"))
    return errors

def validate(registry, policies):
    errors = []
    if not isinstance(registry, dict) or registry.get("schema_version") != "1.0" or not isinstance(registry.get("providers"), list):
        return ["registry must contain schema_version '1.0' and a providers array"]
    if not isinstance(policies, dict) or policies.get("schema_version") != "1.0" or not isinstance(policies.get("policies"), list):
        return ["policies must contain schema_version '1.0' and a policies array"]
    errors += scan_secrets(registry) + scan_secrets(policies)
    providers = {}
    for i, p in enumerate(registry["providers"]):
        where = f"providers[{i}]"
        if not isinstance(p, dict):
            errors.append(f"{where} must be an object"); continue
        pid = p.get("provider_id")
        if not isinstance(pid, str) or not ID.fullmatch(pid):
            errors.append(f"{where}.provider_id is invalid"); continue
        if pid in providers: errors.append(f"duplicate provider_id: {pid}")
        providers[pid] = p
        provider_type = p.get("provider_type")
        if not isinstance(provider_type, str) or provider_type not in PROVIDER_TYPES: errors.append(f"{where}.provider_type is invalid")
        if not isinstance(p.get("host"), str) or not p["host"].strip() or "/" in p["host"] or "://" in p["host"]:
            errors.append(f"{where}.host must be a hostname, not a URL")
        if not isinstance(p.get("enabled"), bool): errors.append(f"{where}.enabled must be boolean")
        caps = p.get("capabilities")
        if (not isinstance(caps, list) or any(not isinstance(c, str) for c in caps)
                or len(caps) != len(set(caps)) or any(c not in CAPABILITIES for c in caps)):
            errors.append(f"{where}.capabilities contains invalid or duplicate capabilities")
        if "credential_ref" in p and (not isinstance(p["credential_ref"], str) or not p["credential_ref"].strip()):
            errors.append(f"{where}.credential_ref must be a protected secret reference")
    seen = set()
    for i, policy in enumerate(policies["policies"]):
        where = f"policies[{i}]"
        if not isinstance(policy, dict):
            errors.append(f"{where} must be an object"); continue
        pid, provider = policy.get("policy_id"), policy.get("provider_id")
        if not isinstance(pid, str) or not ID.fullmatch(pid): errors.append(f"{where}.policy_id is invalid")
        if isinstance(pid, str) and ID.fullmatch(pid):
            if pid in seen: errors.append(f"duplicate policy_id: {pid}")
            seen.add(pid)
        if not isinstance(provider, str) or provider not in providers:
            errors.append(f"{where}.provider_id is not registered")
        direction = policy.get("direction")
        if not isinstance(direction, str) or direction not in DIRECTIONS: errors.append(f"{where}.direction is invalid")
        authority = policy.get("authority")
        if not isinstance(authority, str) or authority not in AUTHORITIES: errors.append(f"{where}.authority must be explicit")
        scope = policy.get("object_scope")
        if not isinstance(scope, list) or not scope or any(not isinstance(x, str) or not x.strip() for x in scope) or len(scope) != len(set(scope)):
            errors.append(f"{where}.object_scope must be a non-empty unique string array")
        if not isinstance(policy.get("allow_mutation"), bool): errors.append(f"{where}.allow_mutation must be boolean")
        if policy.get("approval_required") is not True: errors.append(f"{where}.approval_required must be true")
        conflict_strategy = policy.get("conflict_strategy")
        if not isinstance(conflict_strategy, str) or conflict_strategy not in CONFLICTS: errors.append(f"{where}.conflict_strategy must be reject or manual_review")
        if policy.get("allow_mutation") is True and policy.get("approval_required") is not True:
            errors.append(f"{where}: mutation without approval is forbidden")
        if isinstance(provider, str) and provider in providers and providers[provider].get("enabled") is not True:
            # Valid configuration, but deliberately inactive; never silently activate it.
            pass
    return errors

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--registry", required=True)
    parser.add_argument("--policies", required=True)
    args = parser.parse_args()
    registry, err = load(args.registry)
    if err: print(f"registry: {err}", file=sys.stderr); return 2
    policies, err = load(args.policies)
    if err: print(f"policies: {err}", file=sys.stderr); return 2
    errors = validate(registry, policies)
    if errors:
        print(f"vendor-config-validate: rejected ({len(errors)} error(s))", file=sys.stderr)
        for error in errors: print(f" - {error}", file=sys.stderr)
        return 1
    print(json.dumps({"status": "valid", "providers": len(registry["providers"]), "policies": len(policies["policies"]), "execution_enabled": False}, sort_keys=True))
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
