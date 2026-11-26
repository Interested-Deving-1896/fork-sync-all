#!/usr/bin/env python3
"""Validate the declarative FSA self-build/self-operation pipeline contract.

This validator is deliberately read-only: it never dispatches workflows or
executes engine entrypoints.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys


REQUIRED_AUTHORITIES = {
    "lifecycle_owner": "issue-962",
    "build_integration_owner": "issue-1143",
    "authorization_authority": "issue-1011",
    "workflow_dispatch_authority": "issue-1136",
    "runner_lifecycle_authority": "issue-1015",
}
REQUIRED_STAGES = {
    "bootstrap-preflight", "discover", "plan", "validate-authorize",
    "build", "test-verify", "stage-checkpoint", "operate", "reconcile-report",
}
ALLOWED_STATUS = {"planned", "blocked", "registered", "verified", "deprecated"}


def validate(data: dict) -> list[str]:
    errors: list[str] = []
    if data.get("schema_version") != 1:
        errors.append("schema_version must be 1")
    if data.get("id") != "fsa-self-build-operation":
        errors.append("unexpected pipeline id")
    if data.get("workflow_group") != "Full Pipeline":
        errors.append("pipeline must be registered in Full Pipeline workflow group")
    if data.get("full_chain_flush_member") is not False:
        errors.append("self-build pipeline must not implicitly join Full Chain Flush")
    for key, expected in REQUIRED_AUTHORITIES.items():
        if data.get(key) != expected:
            errors.append(f"{key} must remain {expected}")

    modes = data.get("modes", {})
    for mode in ("audit", "plan", "offline_rehearsal"):
        if mode not in modes:
            errors.append(f"missing execution mode: {mode}")
    for mode in ("audit", "plan"):
        if modes.get(mode, {}).get("writes") is not False:
            errors.append(f"{mode} mode must explicitly prohibit writes")
    for mode in ("audit", "plan"):
        if modes.get(mode, {}).get("dispatches") is not False:
            errors.append(f"{mode} mode must explicitly prohibit dispatches")
    if modes.get("isolated_build", {}).get("requires_explicit_authorization") is not True:
        errors.append("isolated_build must require explicit authorization")
    if modes.get("live_operation", {}).get("requires_operation_specific_authorization") is not True:
        errors.append("live_operation must require operation-specific authorization")
    if modes.get("publish_deploy_mirror", {}).get("requires_separate_explicit_authorization") is not True:
        errors.append("publish/deploy/mirror must require separate authorization")

    stages = data.get("stages")
    if not isinstance(stages, list) or not stages:
        return errors + ["stages must be a non-empty list"]
    ids = [stage.get("id") for stage in stages if isinstance(stage, dict)]
    if len(ids) != len(stages) or len(ids) != len(set(ids)):
        errors.append("stage IDs must be present and unique")
    missing = REQUIRED_STAGES - set(ids)
    if missing:
        errors.append("missing required stages: " + ", ".join(sorted(missing)))
    known = set(ids)
    by_id = {stage["id"]: stage for stage in stages if isinstance(stage, dict) and "id" in stage}
    for stage in stages:
        if not isinstance(stage, dict):
            continue
        sid = stage.get("id", "<unknown>")
        if stage.get("status") not in ALLOWED_STATUS:
            errors.append(f"{sid}: invalid status")
        if not stage.get("engine"):
            errors.append(f"{sid}: engine reference is required")
        if stage.get("workflow_binding") is None and stage.get("status") in {"registered", "verified"}:
            errors.append(f"{sid}: registered/verified stage requires a workflow binding")
        if not isinstance(stage.get("depends_on"), list):
            errors.append(f"{sid}: depends_on must be a list")
        else:
            for dep in stage["depends_on"]:
                if dep not in known:
                    errors.append(f"{sid}: unknown dependency {dep}")

    # Cycle detection ensures the stage graph is executable in principle.
    visiting: set[str] = set()
    visited: set[str] = set()

    def visit(node: str) -> None:
        if node in visiting:
            errors.append(f"dependency cycle detected at {node}")
            return
        if node in visited or node not in by_id:
            return
        visiting.add(node)
        for dep in by_id[node].get("depends_on", []):
            visit(dep)
        visiting.remove(node)
        visited.add(node)

    for node in ids:
        visit(node)
    return errors


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--manifest", default="config/self-build-operation-pipeline.json")
    args = parser.parse_args()
    path = Path(args.manifest)
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2
    errors = validate(data)
    if errors:
        for error in errors:
            print(f"ERROR: {error}", file=sys.stderr)
        return 1
    print(f"OK: {data['id']} — {len(data['stages'])} stages; read-only validation only")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
