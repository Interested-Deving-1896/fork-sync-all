#!/usr/bin/env python3
"""Build deterministic, non-executable self-build plans from read-only discovery fixtures.

This module deliberately does not query providers, execute repository content,
authorize operations, create workspaces, or write repository refs. It is the
offline contract boundary for the Repository Intelligence integration.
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
_ALLOWED_LICENSE = {"identified", "approved"}
_ALLOWED_PROVENANCE = {"verified"}


class PlanError(ValueError):
    """Raised when discovery evidence is insufficient for a safe plan."""


def _canonical_json(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise PlanError(message)


def _topological_order(selected: dict[str, dict[str, Any]]) -> list[str]:
    """Return stable dependency-first order; reject missing nodes and cycles."""
    visiting: set[str] = set()
    visited: set[str] = set()
    result: list[str] = []

    def visit(component_id: str) -> None:
        if component_id in visited:
            return
        _require(component_id not in visiting, f"dependency cycle includes {component_id}")
        visiting.add(component_id)
        dependencies = selected[component_id].get("dependencies", [])
        _require(isinstance(dependencies, list), f"{component_id}: dependencies must be a list")
        for dependency in sorted(dependencies):
            _require(dependency in selected, f"{component_id}: dependency not selected: {dependency}")
            visit(dependency)
        visiting.remove(component_id)
        visited.add(component_id)
        result.append(component_id)

    for key in sorted(selected):
        visit(key)
    return result


def build_plan(discovery: dict[str, Any], selected_ids: list[str], target: str) -> dict[str, Any]:
    """Create an immutable dry-run plan; no execution or authorization is possible."""
    _require(discovery.get("schema_version") == SCHEMA_VERSION, "unsupported discovery schema_version")
    _require(discovery.get("read_only") is True, "discovery input must be explicitly read_only")
    _require(discovery.get("scope_id"), "discovery scope_id is required")
    coverage = discovery.get("coverage")
    _require(isinstance(coverage, dict), "coverage evidence is required")
    _require(coverage.get("complete") is True, "incomplete discovery coverage blocks planning")
    observations = discovery.get("repositories")
    _require(isinstance(observations, list), "repositories must be a list")
    _require(selected_ids and len(selected_ids) == len(set(selected_ids)), "selected_ids must be non-empty and unique")
    _require(isinstance(target, str) and target.strip(), "target is required")

    by_id: dict[str, dict[str, Any]] = {}
    for item in observations:
        _require(isinstance(item, dict), "repository observations must be objects")
        component_id = item.get("component_id")
        _require(isinstance(component_id, str) and component_id, "component_id is required")
        _require(component_id not in by_id, f"duplicate component_id: {component_id}")
        by_id[component_id] = item

    selected: dict[str, dict[str, Any]] = {}
    for component_id in selected_ids:
        _require(component_id in by_id, f"selected component not found: {component_id}")
        item = by_id[component_id]
        identity = item.get("identity")
        _require(isinstance(identity, dict), f"{component_id}: canonical identity is required")
        for field in ("provider", "instance", "namespace", "name", "immutable_id", "canonical_url"):
            _require(isinstance(identity.get(field), str) and identity[field].strip(),
                     f"{component_id}: identity.{field} is required")
        revision = item.get("revision")
        _require(isinstance(revision, dict), f"{component_id}: revision evidence is required")
        sha = revision.get("commit_sha")
        _require(isinstance(sha, str) and _SHA.fullmatch(sha),
                 f"{component_id}: immutable 40-64 character commit_sha is required")
        _require(revision.get("ref"), f"{component_id}: source ref is required")
        _require(item.get("license_status") in _ALLOWED_LICENSE,
                 f"{component_id}: license evidence is missing, unknown, conflicting, or unapproved")
        _require(item.get("provenance_status") in _ALLOWED_PROVENANCE,
                 f"{component_id}: provenance must be independently verified")
        _require(item.get("freshness") == "current", f"{component_id}: stale or unknown observation blocks planning")
        selected[component_id] = item

    order = _topological_order(selected)
    components = []
    for component_id in order:
        item = selected[component_id]
        revision = item["revision"]
        components.append({
            "component_id": component_id,
            "identity": item["identity"],
            "source": {"ref": revision["ref"], "commit_sha": revision["commit_sha"]},
            "dependencies": sorted(item.get("dependencies", [])),
            "license_status": item["license_status"],
            "provenance_status": item["provenance_status"],
            "evidence_refs": sorted(item.get("evidence_refs", [])),
        })

    body = {
        "schema_version": SCHEMA_VERSION,
        "plan_type": "fsa-self-build",
        "discovery": {
            "scope_id": discovery["scope_id"],
            "observed_at": discovery.get("observed_at"),
            "coverage": coverage,
            "provider_capabilities": discovery.get("provider_capabilities", {}),
        },
        "target": target,
        "component_order": order,
        "components": components,
        "policy_requirements": [
            "global-authorization-gate-1011",
            "isolated-runner-approval",
            "independent-postflight-verification",
            "checkpoint-contract-1126",
        ],
        "execution": {
            "mode": "plan-only",
            "authorized": False,
            "execution_permitted": False,
            "repository_content_execution": False,
            "repository_writes": False,
            "workflow_dispatch": False,
            "publication": False,
            "deployment": False,
            "mirror_propagation": False,
        },
    }
    digest = hashlib.sha256(_canonical_json(body).encode("utf-8")).hexdigest()
    return {**body, "plan_id": f"sha256:{digest}"}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--discovery", required=True, type=Path, help="normalized read-only discovery JSON fixture")
    parser.add_argument("--select", required=True, help="comma-separated component IDs")
    parser.add_argument("--target", required=True, help="declared build target")
    parser.add_argument("--output", type=Path, help="write plan JSON to this local path; stdout otherwise")
    args = parser.parse_args(argv)
    try:
        discovery = json.loads(args.discovery.read_text(encoding="utf-8"))
        plan = build_plan(discovery, [x.strip() for x in args.select.split(",") if x.strip()], args.target)
        rendered = json.dumps(plan, indent=2, sort_keys=True) + "\n"
        if args.output:
            args.output.write_text(rendered, encoding="utf-8")
        else:
            sys.stdout.write(rendered)
    except (OSError, json.JSONDecodeError, PlanError) as exc:
        print(f"self-build-plan: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
