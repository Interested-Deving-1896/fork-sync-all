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
from urllib.parse import urlsplit, urlunsplit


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



def _safe_public_url(value: Any) -> str | None:
    """Drop userinfo, query strings, and fragments before retaining a URL."""
    if not isinstance(value, str) or not value.strip():
        return None
    try:
        parsed = urlsplit(value.strip())
        if parsed.scheme not in {"http", "https", "ssh", "git"} or not parsed.hostname:
            return None
        host_part = parsed.hostname
        if parsed.port:
            host_part = f"{host_part}:{parsed.port}"
        return urlunsplit((parsed.scheme, host_part, parsed.path, "", ""))
    except ValueError:
        return None


def normalize_provider_record(provider: str, host: str, payload: dict[str, Any]) -> dict[str, Any]:
    """Normalize a provider API object without treating mutable names as identity."""
    if not isinstance(payload, dict):
        raise ValueError("provider payload must be an object")
    repository_id = payload.get("id")
    if not isinstance(repository_id, (str, int)) or isinstance(repository_id, bool) or not str(repository_id).strip():
        raise ValueError("provider payload has no immutable repository id")
    full_name = payload.get("full_name") or payload.get("path_with_namespace")
    if not isinstance(full_name, str) or not full_name.strip():
        owner = payload.get("owner")
        owner_name = owner.get("login") if isinstance(owner, dict) else None
        name = payload.get("name") or payload.get("path")
        full_name = f"{owner_name}/{name}" if owner_name and name else None
    if not isinstance(full_name, str) or "/" not in full_name:
        raise ValueError("provider payload has no qualified repository name")
    clone_url = _safe_public_url(payload.get("clone_url") or payload.get("http_url_to_repo"))
    canonical_url = _safe_public_url(payload.get("html_url") or payload.get("web_url"))
    default_branch = payload.get("default_branch")
    return {
        "provider": provider.lower(),
        "host": host.lower(),
        "identity": {
            "repository_id": str(repository_id),
            "node_id": payload.get("node_id"),
        },
        "current_full_name": full_name,
        "canonical_url": canonical_url,
        "clone_url": clone_url,
        "default_branch": default_branch,
        "evidence": [{
            "kind": f"{provider.lower()}-repository-api",
            "value": "immutable repository ID and current locator normalized from provider metadata",
        }],
    }


def audit_lineage(registry: dict[str, Any]) -> dict[str, Any]:
    """Audit explicit lineage references; never infer relationships from names."""
    errors = validate_registry(registry)
    if errors:
        return {"status": "invalid-registry", "findings": errors, "writes_performed": False}
    repositories = registry["repositories"]
    findings: list[dict[str, Any]] = []
    by_scope_name: dict[tuple[str, str, str], list[int]] = {}
    for index, repo in enumerate(repositories):
        scope = (_provider_key(repo["provider"], repo["host"]), repo["current_full_name"].lower())
        by_scope_name.setdefault(scope, []).append(index)

    graph: dict[int, set[int]] = {i: set() for i in range(len(repositories))}
    for index, repo in enumerate(repositories):
        seen_edges: set[tuple[str, str]] = set()
        for edge in repo.get("lineage", []):
            if not isinstance(edge, dict):
                findings.append({"code": "invalid-lineage-edge", "repository": repo["current_full_name"]})
                continue
            relation, target = edge.get("relation"), edge.get("target")
            if relation not in {"forked-from", "mirrors", "imports-from", "supersedes", "packages-from"} or not isinstance(target, str) or not target.strip():
                findings.append({"code": "invalid-lineage-edge", "repository": repo["current_full_name"]})
                continue
            edge_key = (relation, target.lower())
            if edge_key in seen_edges:
                findings.append({"code": "duplicate-lineage-edge", "repository": repo["current_full_name"], "target": target})
                continue
            seen_edges.add(edge_key)
            matches = by_scope_name.get((_provider_key(repo["provider"], repo["host"]), target.lower()), [])
            if len(matches) == 0:
                findings.append({"code": "unresolved-lineage-target", "repository": repo["current_full_name"], "target": target})
            elif len(matches) > 1:
                findings.append({"code": "ambiguous-lineage-target", "repository": repo["current_full_name"], "target": target})
            elif matches[0] == index:
                findings.append({"code": "self-referential-lineage", "repository": repo["current_full_name"], "target": target})
            else:
                graph[index].add(matches[0])

    visiting: set[int] = set()
    visited: set[int] = set()
    cycles: set[tuple[str, ...]] = set()

    def walk(node: int, path: list[int]) -> None:
        if node in visiting:
            start = path.index(node) if node in path else 0
            cycle = tuple(sorted(repositories[i]["current_full_name"] for i in path[start:]))
            cycles.add(cycle)
            return
        if node in visited:
            return
        visiting.add(node)
        for target in graph[node]:
            walk(target, path + [target])
        visiting.remove(node)
        visited.add(node)

    for node in graph:
        walk(node, [node])
    for cycle in sorted(cycles):
        findings.append({"code": "lineage-cycle", "repositories": list(cycle)})
    return {
        "status": "clean" if not findings else "needs-review",
        "findings": findings,
        "repositories_audited": len(repositories),
        "writes_performed": False,
    }


def verify_rename_observation(provider: str, host: str, repository_id: str | int,
                              expected_full_name: str, observed: dict[str, Any]) -> dict[str, Any]:
    """Verify a supplied post-rename provider observation; performs no API call."""
    try:
        normalized = normalize_provider_record(provider, host, observed)
    except ValueError as exc:
        return {"status": "unverified", "reasons": ["invalid-provider-observation", str(exc)], "writes_performed": False}
    reasons = []
    if str(normalized["identity"]["repository_id"]) != str(repository_id):
        reasons.append("immutable-repository-id-mismatch")
    if normalized["current_full_name"].lower() != expected_full_name.strip().lower():
        reasons.append("current-full-name-mismatch")
    return {
        "status": "verified" if not reasons else "unverified",
        "provider": provider.lower(),
        "host": host.lower(),
        "repository_id": str(repository_id),
        "expected_full_name": expected_full_name,
        "observed_full_name": normalized["current_full_name"],
        "reasons": reasons or ["immutable-id-and-expected-name-match"],
        "writes_performed": False,
    }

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
    parser.add_argument("--audit-lineage", action="store_true", help="Audit explicit registry lineage references")
    args = parser.parse_args(argv)
    try:
        registry = json.loads(Path(args.registry).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        print(json.dumps({"status": "error", "reasons": [str(exc)]}, indent=2))
        return 2
    if args.audit_lineage:
        output = audit_lineage(registry)
    elif not args.provider:
        parser.error("--provider is required unless --audit-lineage is used")
    elif args.plan_rename:
        output = plan_rename(registry, args.provider, args.host, args.repository_id, args.plan_rename)
    else:
        output = resolve(registry, args.provider, args.host, args.repository_id, args.current_full_name)
    print(json.dumps(output, indent=2, sort_keys=True))
    return 0 if output["status"] in {"resolved", "planned", "clean", "verified"} else 1


if __name__ == "__main__":
    raise SystemExit(main())
