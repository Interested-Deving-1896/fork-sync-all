#!/usr/bin/env python3
"""Offline, deterministic planner for cross-project contract-conformance work.

This module consumes an explicitly supplied snapshot. It never discovers projects,
reads provider state, edits repositories, dispatches workflows, or authorizes work.
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ENGINE_ID = "agnostic-cross-project-planning"
CONTRACT = "agnostic-cross-project-plan/v1"
VALID_EVIDENCE = {"verified", "partial", "missing", "failed", "stale", "blocked", "unknown"}
BLOCKING_EVIDENCE = VALID_EVIDENCE - {"verified"}


class PlanError(ValueError):
    """Raised when an input plan is malformed or unsafe."""


def _timestamp(value: str, field: str) -> datetime:
    if not isinstance(value, str):
        raise PlanError(f"{field} must be an ISO-8601 string")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise PlanError(f"{field} must be a valid ISO-8601 timestamp") from exc
    if parsed.tzinfo is None:
        raise PlanError(f"{field} must include a timezone")
    return parsed.astimezone(timezone.utc)


def _nonempty(value: Any, field: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise PlanError(f"{field} must be a non-empty string")
    return value.strip()


def _unique_strings(value: Any, field: str) -> list[str]:
    if not isinstance(value, list) or any(not isinstance(x, str) or not x.strip() for x in value):
        raise PlanError(f"{field} must be an array of non-empty strings")
    result = [x.strip() for x in value]
    if len(result) != len(set(result)):
        raise PlanError(f"{field} must not contain duplicates")
    return result


def build_plan(snapshot: dict[str, Any]) -> dict[str, Any]:
    """Validate a supplied project/contract/evidence snapshot and plan safe work."""
    if not isinstance(snapshot, dict) or snapshot.get("schema") != CONTRACT:
        raise PlanError(f"schema must equal {CONTRACT}")
    if snapshot.get("mode") != "read-only":
        raise PlanError("mode must be read-only")
    if snapshot.get("execution_authorized") is not False:
        raise PlanError("execution_authorized must be false")
    assessed_at = _timestamp(snapshot.get("assessed_at"), "assessed_at")

    raw_projects = snapshot.get("projects")
    raw_contracts = snapshot.get("contracts")
    raw_evidence = snapshot.get("evidence")
    if not isinstance(raw_projects, list) or not raw_projects:
        raise PlanError("projects must be a non-empty array")
    if not isinstance(raw_contracts, list) or not raw_contracts:
        raise PlanError("contracts must be a non-empty array")
    if not isinstance(raw_evidence, list):
        raise PlanError("evidence must be an array")

    projects: dict[str, dict[str, Any]] = {}
    for item in raw_projects:
        if not isinstance(item, dict):
            raise PlanError("each project must be an object")
        project_id = _nonempty(item.get("id"), "project.id")
        if project_id in projects:
            raise PlanError(f"duplicate project id: {project_id}")
        projects[project_id] = {
            "id": project_id,
            "repository": _nonempty(item.get("repository"), f"{project_id}.repository"),
            "depends_on": _unique_strings(item.get("depends_on", []), f"{project_id}.depends_on"),
            "required_contracts": _unique_strings(item.get("required_contracts", []), f"{project_id}.required_contracts"),
        }

    contracts: dict[str, str] = {}
    for item in raw_contracts:
        if not isinstance(item, dict):
            raise PlanError("each contract must be an object")
        contract_id = _nonempty(item.get("id"), "contract.id")
        version = _nonempty(item.get("version"), f"{contract_id}.version")
        if contract_id in contracts:
            raise PlanError(f"duplicate contract id: {contract_id}")
        contracts[contract_id] = version

    for project in projects.values():
        for dep in project["depends_on"]:
            if dep not in projects:
                raise PlanError(f"unknown dependency {dep} for {project['id']}")
        for contract_id in project["required_contracts"]:
            if contract_id not in contracts:
                raise PlanError(f"unknown contract {contract_id} for {project['id']}")

    evidence_by_key: dict[tuple[str, str], dict[str, Any]] = {}
    for item in raw_evidence:
        if not isinstance(item, dict):
            raise PlanError("each evidence item must be an object")
        project_id = _nonempty(item.get("project_id"), "evidence.project_id")
        contract_id = _nonempty(item.get("contract_id"), "evidence.contract_id")
        key = (project_id, contract_id)
        if project_id not in projects or contract_id not in contracts:
            raise PlanError(f"evidence references unknown project/contract: {key}")
        if key in evidence_by_key:
            raise PlanError(f"duplicate evidence for {key}")
        status = _nonempty(item.get("status"), f"evidence[{key}].status")
        if status not in VALID_EVIDENCE:
            raise PlanError(f"unsupported evidence status: {status}")
        observed_at = _timestamp(item.get("observed_at"), f"evidence[{key}].observed_at")
        revision = _nonempty(item.get("revision"), f"evidence[{key}].revision")
        scope = _nonempty(item.get("scope"), f"evidence[{key}].scope")
        # A verified claim is accepted only when it is explicitly bound to this
        # project, exact contract/version, non-empty scope/revision and fresh time.
        if status == "verified":
            if item.get("contract_version") != contracts[contract_id]:
                raise PlanError(f"verified evidence has contract-version mismatch: {key}")
            if item.get("project_id") != project_id or observed_at > assessed_at:
                raise PlanError(f"verified evidence is not temporally/project bound: {key}")
            if item.get("complete") is not True:
                raise PlanError(f"verified evidence must declare complete=true: {key}")
        evidence_by_key[key] = {
            "status": status,
            "revision": revision,
            "scope": scope,
            "observed_at": observed_at,
        }

    # Deterministic topological order. A cycle is a hard planning error.
    remaining = {key: set(value["depends_on"]) for key, value in projects.items()}
    ordered: list[str] = []
    while remaining:
        ready = sorted(key for key, deps in remaining.items() if not deps)
        if not ready:
            raise PlanError("project dependency graph contains a cycle")
        for key in ready:
            ordered.append(key)
            remaining.pop(key)
        for deps in remaining.values():
            deps.difference_update(ready)

    work_items = []
    for project_id in ordered:
        project = projects[project_id]
        checks = []
        for contract_id in sorted(project["required_contracts"]):
            evidence = evidence_by_key.get((project_id, contract_id))
            status = evidence["status"] if evidence else "missing"
            checks.append({
                "contract_id": contract_id,
                "required_version": contracts[contract_id],
                "evidence_status": status,
                "conformant": status == "verified",
                "next_action": "retain-verified-evidence" if status == "verified" else "produce-or-review-conformance-evidence",
            })
        blockers = [x["contract_id"] for x in checks if x["evidence_status"] in BLOCKING_EVIDENCE]
        work_items.append({
            "project_id": project_id,
            "repository": project["repository"],
            "depends_on": project["depends_on"],
            "contract_checks": checks,
            "blocking_contracts": blockers,
            "status": "conformant" if not blockers else "work-required",
        })

    return {
        "schema": "agnostic-cross-project-plan-result/v1",
        "engine": ENGINE_ID,
        "assessed_at": assessed_at.isoformat().replace("+00:00", "Z"),
        "mode": "read-only",
        "execution_authorized": False,
        "provider_access": False,
        "repository_mutations": False,
        "workflow_dispatch": False,
        "merge_or_mirror": False,
        "project_order": ordered,
        "work_items": work_items,
        "summary": {
            "projects": len(projects),
            "contracts": len(contracts),
            "required_checks": sum(len(x["contract_checks"]) for x in work_items),
            "conformant_checks": sum(1 for x in work_items for c in x["contract_checks"] if c["conformant"]),
            "outstanding_checks": sum(len(x["blocking_contracts"]) for x in work_items),
        },
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("snapshot", help="JSON snapshot to plan")
    parser.add_argument("--output", help="write result JSON to this path (default: stdout)")
    args = parser.parse_args(argv)
    try:
        snapshot = json.loads(Path(args.snapshot).read_text(encoding="utf-8"))
        result = build_plan(snapshot)
    except (OSError, json.JSONDecodeError, PlanError) as exc:
        print(f"planning-error: {exc}", file=sys.stderr)
        return 2
    rendered = json.dumps(result, indent=2, sort_keys=True) + "\n"
    if args.output:
        Path(args.output).write_text(rendered, encoding="utf-8")
    else:
        sys.stdout.write(rendered)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
