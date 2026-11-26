#!/usr/bin/env python3
"""Build deterministic, non-executable self-build plans from read-only discovery fixtures.

This module deliberately does not query providers, execute repository content,
authorize operations, create workspaces, or write repository refs.
"""
from __future__ import annotations
import argparse
import hashlib
import json
import re
import sys
from pathlib import Path
from typing import Any

SCHEMA_VERSION = "1.0"
_SHA = re.compile(r"^[0-9a-f]{40,64}$")

class PlanError(ValueError):
    """Raised when discovery evidence is insufficient for a safe plan."""

def _canonical_json(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)

def _require(condition: bool, message: str) -> None:
    if not condition: raise PlanError(message)

def _string(value: Any, message: str) -> str:
    _require(isinstance(value, str) and bool(value.strip()), message)
    return value

def _string_list(value: Any, message: str, *, unique: bool = False) -> list[str]:
    _require(isinstance(value, list) and all(isinstance(x, str) and x.strip() for x in value), message)
    if unique: _require(len(value) == len(set(value)), message + " (duplicates)")
    return value

def _topological_order(selected: dict[str, dict[str, Any]]) -> list[str]:
    """Return stable dependency-first order; reject malformed refs and cycles."""
    visiting: set[str] = set()
    visited: set[str] = set()
    result: list[str] = []
    def visit(component_id: str) -> None:
        if component_id in visited: return
        _require(component_id not in visiting, f"dependency cycle includes {component_id}")
        visiting.add(component_id)
        dependencies = _string_list(selected[component_id].get("dependencies", []),
                                    f"{component_id}: dependencies must be a string array", unique=True)
        for dependency in sorted(dependencies):
            _require(dependency in selected, f"{component_id}: dependency not selected: {dependency}")
            visit(dependency)
        visiting.remove(component_id); visited.add(component_id); result.append(component_id)
    for key in sorted(selected): visit(key)
    return result

def build_plan(discovery: Any, selected_ids: Any, target: Any) -> dict[str, Any]:
    """Create an immutable dry-run plan; no execution or authorization is possible."""
    _require(isinstance(discovery, dict), "discovery must be an object")
    _require(discovery.get("schema_version") == SCHEMA_VERSION, "unsupported discovery schema_version")
    _require(discovery.get("read_only") is True, "discovery input must be explicitly read_only")
    _string(discovery.get("scope_id"), "discovery scope_id is required")
    observed_at = discovery.get("observed_at")
    _require(observed_at is None or isinstance(observed_at, str), "observed_at must be a string or null")
    coverage = discovery.get("coverage")
    _require(isinstance(coverage, dict), "coverage evidence is required")
    _require(coverage.get("complete") is True, "incomplete discovery coverage blocks planning")
    capabilities = discovery.get("provider_capabilities", {})
    _require(isinstance(capabilities, dict), "provider_capabilities must be an object")
    observations = discovery.get("repositories")
    _require(isinstance(observations, list), "repositories must be a list")
    _require(isinstance(selected_ids, list) and bool(selected_ids), "selected_ids must be a non-empty string array")
    _string_list(selected_ids, "selected_ids must be a non-empty string array", unique=True)
    _string(target, "target is required")

    by_id: dict[str, dict[str, Any]] = {}
    for item in observations:
        _require(isinstance(item, dict), "repository observations must be objects")
        component_id = _string(item.get("component_id"), "component_id is required")
        _require(component_id not in by_id, f"duplicate component_id: {component_id}")
        by_id[component_id] = item

    selected: dict[str, dict[str, Any]] = {}
    for component_id in selected_ids:
        _require(component_id in by_id, f"selected component not found: {component_id}")
        item = by_id[component_id]
        identity = item.get("identity")
        _require(isinstance(identity, dict), f"{component_id}: canonical identity is required")
        for field in ("provider", "instance", "namespace", "name", "immutable_id", "canonical_url"):
            _string(identity.get(field), f"{component_id}: identity.{field} is required")
        revision = item.get("revision")
        _require(isinstance(revision, dict), f"{component_id}: revision evidence is required")
        sha = revision.get("commit_sha")
        _require(isinstance(sha, str) and _SHA.fullmatch(sha) is not None,
                 f"{component_id}: immutable 40-64 character commit_sha is required")
        _string(revision.get("ref"), f"{component_id}: source ref is required")
        _require(item.get("license_status") == "approved",
                 f"{component_id}: license policy must explicitly approve this source")
        _require(item.get("provenance_status") == "verified",
                 f"{component_id}: provenance must be independently verified")
        _require(item.get("freshness") == "current",
                 f"{component_id}: stale or unknown observation blocks planning")
        _string_list(item.get("dependencies", []), f"{component_id}: dependencies must be a string array", unique=True)
        _string_list(item.get("evidence_refs", []), f"{component_id}: evidence_refs must be a string array", unique=True)
        selected[component_id] = item

    order = _topological_order(selected)
    components = []
    for component_id in order:
        item = selected[component_id]
        revision = item["revision"]
        components.append({
            "component_id": component_id, "identity": {field: item["identity"][field] for field in ("provider", "instance", "namespace", "name", "immutable_id", "canonical_url")},
            "source": {"ref": revision["ref"], "commit_sha": revision["commit_sha"]},
            "dependencies": sorted(item.get("dependencies", [])),
            "license_status": item["license_status"],
            "provenance_status": item["provenance_status"],
            "evidence_refs": sorted(item.get("evidence_refs", [])),
        })
    body = {
        "schema_version": SCHEMA_VERSION, "plan_type": "fsa-self-build",
        "discovery": {"scope_id": discovery["scope_id"], "observed_at": observed_at,
                      "coverage": coverage, "provider_capabilities": capabilities},
        "target": target, "component_order": order, "components": components,
        "policy_requirements": ["global-authorization-gate-1011", "isolated-runner-approval",
                                "independent-postflight-verification", "checkpoint-contract-1126"],
        "execution": {"mode": "plan-only", "authorized": False, "execution_permitted": False,
                      "repository_content_execution": False, "repository_writes": False,
                      "workflow_dispatch": False, "publication": False, "deployment": False,
                      "mirror_propagation": False},
    }
    digest = hashlib.sha256(_canonical_json(body).encode("utf-8")).hexdigest()
    return {**body, "plan_id": f"sha256:{digest}"}

def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--discovery", required=True, type=Path)
    parser.add_argument("--select", required=True, help="comma-separated component IDs")
    parser.add_argument("--target", required=True)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args(argv)
    try:
        discovery = json.loads(args.discovery.read_text(encoding="utf-8"))
        plan = build_plan(discovery, [x.strip() for x in args.select.split(",") if x.strip()], args.target)
        rendered = json.dumps(plan, indent=2, sort_keys=True) + "\n"
        if args.output: args.output.write_text(rendered, encoding="utf-8")
        else: sys.stdout.write(rendered)
    except (OSError, json.JSONDecodeError, PlanError) as exc:
        print(f"self-build-plan: {exc}", file=sys.stderr); return 2
    return 0

if __name__ == "__main__": raise SystemExit(main())
