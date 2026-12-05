#!/usr/bin/env python3
"""Read-only, provider-neutral repository identity resolver and rename planner.

Resolution is anchored on provider-qualified immutable repository IDs. Names and
URLs are mutable locators and supporting evidence only. This module never calls
a provider API and never performs mutations.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any


SCHEMA_VERSION = "1.0.0"
VALID_ROLES = {
    "canonical", "upstream", "fork", "mirror", "generation-backend",
    "control-plane", "frontend", "integration", "distribution-feed", "unknown",
}


def _provider_key(provider: str, host: str) -> str:
    return f"{provider.lower()}@{host.lower()}"


def validate_registry(registry: dict[str, Any]) -> list[str]:
    errors: list[str] = []
    if registry.get("schema_version") != SCHEMA_VERSION:
        errors.append(f"schema_version must be {SCHEMA_VERSION}")
    repositories = registry.get("repositories")
    if not isinstance(repositories, list):
        return errors + ["repositories must be an array"]
    seen: set[tuple[str, str]] = set()
    for index, repo in enumerate(repositories):
        prefix = f"repositories[{index}]"
        if not isinstance(repo, dict):
            errors.append(f"{prefix} must be an object")
            continue
        for field in ("provider", "host", "current_full_name"):
            if not isinstance(repo.get(field), str) or not repo[field].strip():
                errors.append(f"{prefix}.{field} is required")
        if repo.get("role", "unknown") not in VALID_ROLES:
            errors.append(f"{prefix}.role is not a supported role")
        identity = repo.get("identity")
        if not isinstance(identity, dict):
            errors.append(f"{prefix}.identity must be an object")
            continue
        if not isinstance(identity.get("repository_id"), (str, int)) or str(identity.get("repository_id", "")).strip() == "":
            errors.append(f"{prefix}.identity.repository_id is required for resolved identity")
        elif all(isinstance(repo.get(k), str) and repo[k].strip() for k in ("provider", "host")):
            key = (_provider_key(repo["provider"], repo["host"]), str(identity["repository_id"]))
            if key in seen:
                errors.append(f"{prefix} duplicates provider-qualified repository ID {key[0]}:{key[1]}")
            seen.add(key)
        aliases = repo.get("aliases", [])
        if not isinstance(aliases, list) or any(not isinstance(a, str) or not a.strip() for a in aliases):
            errors.append(f"{prefix}.aliases must be an array of non-empty strings")
    return errors


def resolve(registry: dict[str, Any], provider: str, host: str,
            repository_id: str | int | None = None,
            current_full_name: str | None = None) -> dict[str, Any]:
    errors = validate_registry(registry)
    if errors:
        return {"status": "invalid-registry", "reasons": errors, "matches": []}
    candidates = [r for r in registry["repositories"]
                  if r["provider"].lower() == provider.lower()
                  and r["host"].lower() == host.lower()]
    if repository_id is None:
        return {
            "status": "needs-review",
            "confidence": "none",
            "reasons": ["immutable-repository-id-required", "names-are-not-identity"],
            "matches": [],
        }
    matches = [r for r in candidates
               if str(r["identity"]["repository_id"]) == str(repository_id)]
    if len(matches) != 1:
        return {
            "status": "needs-review" if not matches else "conflict",
            "confidence": "none",
            "reasons": ["repository-id-not-found" if not matches else "duplicate-provider-id"],
            "matches": [],
        }
    match = matches[0]
    reasons = ["provider-qualified-immutable-id-match"]
    confidence = "high"
    if current_full_name and current_full_name != match["current_full_name"]:
        if current_full_name not in match.get("aliases", []):
            reasons.append("locator-differs-from-registry")
            confidence = "medium"
        else:
            reasons.append("historical-alias-confirmed")
    return {
        "status": "resolved" if confidence == "high" else "needs-review",
        "confidence": confidence,
        "reasons": reasons,
        "matches": [match],
    }


def plan_rename(registry: dict[str, Any], provider: str, host: str,
                repository_id: str | int | None, target_full_name: str) -> dict[str, Any]:
    result = resolve(registry, provider, host, repository_id)
    if result["status"] != "resolved":
        return {"status": "blocked", "operation": "rename", "reasons": result["reasons"], "writes_performed": False}
    target = target_full_name.strip().lower()
    if not target or "/" not in target:
        return {"status": "blocked", "operation": "rename", "reasons": ["target-must-be-owner-slash-repository"], "writes_performed": False}
    selected = result["matches"][0]
    collisions = [r for r in registry["repositories"]
                  if r is not selected
                  and r["provider"].lower() == provider.lower()
                  and r["host"].lower() == host.lower()
                  and r["current_full_name"].lower() == target]
    if collisions:
        return {"status": "blocked", "operation": "rename", "reasons": ["target-name-collision"], "writes_performed": False}
    return {
        "status": "planned",
        "operation": "rename",
        "provider": provider,
        "host": host,
        "repository_id": str(repository_id),
        "from": selected["current_full_name"],
        "to": target_full_name.strip(),
        "requires_explicit_authorization": True,
        "requires_fresh_preflight": True,
        "writes_performed": False,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--registry", required=True, help="Path to versioned identity registry JSON")
    parser.add_argument("--provider", help="Provider key, e.g. github")
    parser.add_argument("--host", default="github.com")
    parser.add_argument("--repository-id")
    parser.add_argument("--current-full-name")
    parser.add_argument("--plan-rename", metavar="OWNER/REPOSITORY")
    args = parser.parse_args(argv)
    try:
        registry = json.loads(Path(args.registry).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        print(json.dumps({"status": "error", "reasons": [str(exc)]}, indent=2))
        return 2
    if not args.provider:
        parser.error("--provider is required")
    if args.plan_rename:
        output = plan_rename(registry, args.provider, args.host, args.repository_id, args.plan_rename)
    else:
        output = resolve(registry, args.provider, args.host, args.repository_id, args.current_full_name)
    print(json.dumps(output, indent=2, sort_keys=True))
    return 0 if output["status"] in {"resolved", "planned"} else 1


if __name__ == "__main__":
    raise SystemExit(main())
