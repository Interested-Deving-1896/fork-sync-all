#!/usr/bin/env python3
"""Inventory GitHub Actions workflow jobs and their execution boundaries.

This is a read-only static inventory. It does not dispatch workflows, inspect
live runner instances, expand expressions, or claim that conditional jobs run.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parents[1]


def workflow_files(root: Path) -> list[Path]:
    """Find workflow YAML files, including nested component workflows."""
    return sorted(
        path for path in root.rglob("*")
        if path.is_file()
        and path.suffix.lower() in {".yml", ".yaml"}
        and path.parent.name == "workflows"
        and ".git" not in path.parts
    )


def matrix_estimate(strategy: Any) -> dict[str, Any]:
    if not isinstance(strategy, dict) or not isinstance(strategy.get("matrix"), dict):
        return {"dimensions": {}, "base_combinations": None, "include_count": 0, "exclude_count": 0}
    matrix = strategy["matrix"]
    dimensions = {
        key: len(value) for key, value in matrix.items()
        if key not in {"include", "exclude"} and isinstance(value, list)
    }
    base = 1
    for count in dimensions.values():
        base *= count
    if not dimensions:
        base = 1
    return {
        "dimensions": dimensions,
        "base_combinations": base,
        "include_count": len(matrix.get("include", [])) if isinstance(matrix.get("include"), list) else 0,
        "exclude_count": len(matrix.get("exclude", [])) if isinstance(matrix.get("exclude"), list) else 0,
    }


def summarize_job(name: str, job: Any) -> dict[str, Any]:
    if not isinstance(job, dict):
        return {"job_id": name, "invalid_job_definition": True}
    permissions = job.get("permissions", "inherit-or-workflow-default")
    environment = job.get("environment")
    if isinstance(environment, dict):
        environment = environment.get("name", "dynamic")
    steps = job.get("steps", [])
    referenced_actions = []
    if isinstance(steps, list):
        referenced_actions = [
            str(step["uses"]) for step in steps
            if isinstance(step, dict) and isinstance(step.get("uses"), str)
        ]
    return {
        "job_id": name,
        "name": job.get("name"),
        "runs_on": job.get("runs-on"),
        "reusable_workflow": job.get("uses"),
        "needs": job.get("needs", []),
        "if": job.get("if"),
        "environment": environment,
        "permissions": permissions,
        "concurrency": job.get("concurrency"),
        "timeout_minutes": job.get("timeout-minutes"),
        "strategy_matrix": matrix_estimate(job.get("strategy")),
        "step_count": len(steps) if isinstance(steps, list) else None,
        "actions": referenced_actions,
        "container": job.get("container"),
        "services": sorted(job.get("services", {}).keys()) if isinstance(job.get("services"), dict) else [],
        "classification": "unassigned",
        "classification_reason": "Static inventory only; execution contract not yet declared",
    }


def inventory(root: Path) -> dict[str, Any]:
    files: list[dict[str, Any]] = []
    errors: list[dict[str, str]] = []
    total_jobs = 0
    for path in workflow_files(root):
        relative = path.relative_to(root).as_posix()
        try:
            document = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        except (OSError, yaml.YAMLError) as exc:
            errors.append({"workflow": relative, "error": str(exc)})
            continue
        if not isinstance(document, dict):
            errors.append({"workflow": relative, "error": "workflow root is not a mapping"})
            continue
        raw_jobs = document.get("jobs", {})
        if not isinstance(raw_jobs, dict):
            errors.append({"workflow": relative, "error": "jobs is not a mapping"})
            continue
        jobs = [summarize_job(str(key), value) for key, value in raw_jobs.items()]
        total_jobs += len(jobs)
        files.append({
            "path": relative,
            "name": document.get("name"),
            # PyYAML's YAML 1.1 resolver may decode GitHub Actions
            # "on" as boolean True; accept both representations.
            "triggers": sorted(str(key) for key in (document.get("on", document.get(True)) or {}).keys())
                if isinstance(document.get("on", document.get(True)), dict)
                else document.get("on", document.get(True)),
            "workflow_permissions": document.get("permissions", "platform-default"),
            "job_count": len(jobs),
            "jobs": jobs,
        })
    return {
        "schema_version": 1,
        "inventory_type": "static-read-only",
        "workflow_file_count": len(files) + len(errors),
        "parsed_workflow_file_count": len(files),
        "job_definition_count": total_jobs,
        "unassigned_job_count": total_jobs,
        "live_runner_capacity_inferred": False,
        "matrix_counts_are_estimates": True,
        "workflows": files,
        "errors": errors,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--output", type=Path, help="write JSON to this path; stdout otherwise")
    args = parser.parse_args()
    result = inventory(args.root.resolve())
    rendered = json.dumps(result, indent=2, sort_keys=True) + "\n"
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(rendered, encoding="utf-8")
    else:
        print(rendered, end="")
    return 1 if result["errors"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
