#!/usr/bin/env python3
"""Read-only GitHub Actions run/artifact metadata inventory; never downloads artifacts."""
from __future__ import annotations
import argparse
import importlib.util
import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location(
    "automation_provider_inventory", ROOT / "scripts" / "automation-provider-inventory.py"
)
if SPEC is None or SPEC.loader is None:
    raise RuntimeError("shared provider inventory module unavailable")
PROVIDER = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(PROVIDER)
PAGE_SIZE = 100
MAX_PAGES = 100


class EvidenceError(RuntimeError):
    pass


def _items(payload: Any, key: str) -> list[dict[str, Any]]:
    if not isinstance(payload, dict) or not isinstance(payload.get(key), list):
        raise EvidenceError("GitHub returned an invalid Actions collection")
    if any(not isinstance(item, dict) for item in payload[key]):
        raise EvidenceError("GitHub returned a malformed Actions collection item")
    return payload[key]


def _pages(host: str, endpoint: str, key: str, limit: int) -> tuple[list[dict[str, Any]], bool]:
    result: list[dict[str, Any]] = []
    for page in range(1, MAX_PAGES + 1):
        separator = "&" if "?" in endpoint else "?"
        payload = PROVIDER.get_json(
            "github", host, f"{endpoint}{separator}per_page={PAGE_SIZE}&page={page}"
        )
        batch = _items(payload, key)
        remaining = limit - len(result)
        result.extend(batch[:remaining])
        if len(result) >= limit and (len(batch) > remaining or len(batch) == PAGE_SIZE):
            return result, True
        if len(batch) < PAGE_SIZE:
            return result, False
    return result, True



def _integer(value: Any) -> int | None:
    return value if isinstance(value, int) and not isinstance(value, bool) and value >= 0 else None


def _text(value: Any, maximum: int = 2048) -> str | None:
    return value.replace("\x00", "")[:maximum] if isinstance(value, str) else None


def inventory(namespace: str, host: str = "", max_projects: int = 25,
              max_runs_per_project: int = 20, max_artifacts_per_run: int = 20,
              project_offset: int = 0, max_jobs_per_run: int = 100) -> dict[str, Any]:
    PROVIDER.validate_scope("github", host, namespace)
    if min(max_projects, max_runs_per_project, max_artifacts_per_run, max_jobs_per_run) < 1 or project_offset < 0:
        raise EvidenceError("inventory limits must be positive and project offset non-negative")
    PROVIDER.verify_namespace("github", host, namespace)
    all_projects = PROVIDER.project_coordinates("github", host, namespace, False)
    selected = all_projects[project_offset:project_offset + max_projects]
    partial = project_offset > 0 or project_offset + len(selected) < len(all_projects)
    repositories: list[dict[str, Any]] = []
    failures: list[dict[str, str]] = []
    base = PROVIDER.api_base("github", host)
    for project in selected:
        repo_partial = False
        try:
            raw_runs, run_limit = _pages(
                host, f"{base}/repos/{project}/actions/runs", "workflow_runs", max_runs_per_project
            )
            repo_partial |= run_limit
            runs = []
            for run in raw_runs:
                run_id = _integer(run.get("id"))
                if run_id is None:
                    repo_partial = True
                    continue
                artifact_error = None
                job_error = None
                try:
                    raw_jobs, job_limit = _pages(
                        host, f"{base}/repos/{project}/actions/runs/{run_id}/jobs",
                        "jobs", max_jobs_per_run,
                    )
                except (PROVIDER.ProviderError, EvidenceError, OSError) as exc:
                    raw_jobs, job_limit = [], False
                    job_error = str(exc)[:256]
                jobs = []
                for job in raw_jobs:
                    job_id = _integer(job.get("id"))
                    if job_id is None:
                        repo_partial = True
                        continue
                    raw_steps = job.get("steps", [])
                    if not isinstance(raw_steps, list):
                        raw_steps = []
                        job_error = job_error or "GitHub returned malformed job steps"
                    steps = []
                    for step in raw_steps:
                        if not isinstance(step, dict):
                            job_error = job_error or "GitHub returned malformed job step"
                            continue
                        steps.append({
                            "number": _integer(step.get("number")),
                            "status": _text(step.get("status"), 64),
                            "conclusion": _text(step.get("conclusion"), 64),
                        })
                    jobs.append({
                        "id": job_id,
                        "name": _text(job.get("name"), 512),
                        "status": _text(job.get("status"), 64),
                        "conclusion": _text(job.get("conclusion"), 64),
                        "started_at": _text(job.get("started_at"), 64),
                        "completed_at": _text(job.get("completed_at"), 64),
                        "steps": steps,
                    })
                repo_partial |= job_limit or job_error is not None
                try:
                    raw_artifacts, artifact_limit = _pages(
                        host, f"{base}/repos/{project}/actions/runs/{run_id}/artifacts",
                        "artifacts", max_artifacts_per_run,
                    )
                except (PROVIDER.ProviderError, EvidenceError, OSError) as exc:
                    raw_artifacts, artifact_limit = [], False
                    artifact_error = str(exc)[:256]
                artifacts = []
                for artifact in raw_artifacts:
                    artifact_id = _integer(artifact.get("id"))
                    if artifact_id is None:
                        repo_partial = True
                        continue
                    artifacts.append({
                        "id": artifact_id,
                        "name": _text(artifact.get("name"), 512),
                        "size_in_bytes": _integer(artifact.get("size_in_bytes")),
                        "expired": artifact.get("expired") if isinstance(artifact.get("expired"), bool) else None,
                        "created_at": _text(artifact.get("created_at"), 64),
                        "expires_at": _text(artifact.get("expires_at"), 64),
                        "digest": _text(artifact.get("digest"), 128),
                    })
                repo_partial |= artifact_limit or artifact_error is not None
                runs.append({
                    "id": run_id,
                    "workflow_id": _integer(run.get("workflow_id")),
                    "run_number": _integer(run.get("run_number")),
                    "run_attempt": _integer(run.get("run_attempt")),
                    "name": _text(run.get("name"), 512),
                    "path": _text(run.get("path"), 1024),
                    "event": _text(run.get("event"), 128),
                    "status": _text(run.get("status"), 64),
                    "conclusion": _text(run.get("conclusion"), 64),
                    "head_branch": _text(run.get("head_branch"), 512),
                    "head_sha": _text(run.get("head_sha"), 64),
                    "created_at": _text(run.get("created_at"), 64),
                    "updated_at": _text(run.get("updated_at"), 64),
                    "run_started_at": _text(run.get("run_started_at"), 64),
                    "html_url": _text(run.get("html_url"), 2048),
                    "jobs": jobs,
                    "job_coverage": {
                        "complete": not job_limit and job_error is None,
                        "limit_reached": job_limit,
                        "error": job_error,
                    },
                    "artifacts": artifacts,
                    "artifact_coverage": {
                        "complete": not artifact_limit and artifact_error is None,
                        "limit_reached": artifact_limit,
                        "error": artifact_error,
                    },
                })
            repositories.append({
                "repository": project, "runs": runs,
                "coverage": {"complete": not repo_partial, "run_limit_reached": run_limit},
            })
            partial |= repo_partial
        except (PROVIDER.ProviderError, EvidenceError, OSError) as exc:
            failures.append({"repository": project, "status": "inaccessible-or-unverified",
                             "reason": str(exc)[:256]})
            partial = True
    return {
        "schema_version": "1.0",
        "evidence_kind": "github-actions-run-artifact-metadata",
        "provider": "github",
        "namespace": namespace,
        "scope": {
            "repository_count_discovered": len(all_projects),
            "repository_count_selected": len(repositories) + len(failures),
            "repository_limit": max_projects,
            "project_offset": project_offset,
            "run_limit_per_repository": max_runs_per_project,
            "artifact_limit_per_run": max_artifacts_per_run,
            "job_limit_per_run": max_jobs_per_run,
            "page_size": PAGE_SIZE,
        },
        "coverage": "partial" if partial or failures else "complete-for-visible-repositories",
        "repositories": repositories,
        "failures": failures,
        "safety": {
            "read_only": True, "provider_writes": False, "automation_executed": False,
            "artifact_archives_downloaded": False, "artifact_contents_inspected": False,
            "secret_values_collected": False, "credentials_serialized": False,
        },
        "limitations": [
            "Collects GitHub Actions run, job, step-status, and artifact metadata only; no logs or artifact archives are fetched.",
            "Only repositories visible to the supplied read token are discoverable.",
            "Limits and inaccessible provider responses produce partial coverage.",
            "Run metadata is evidence of observed execution, not independent attestation of correctness or artifact trust.",
            "Other providers require separate run/artifact evidence adapters.",
        ],
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--namespace", required=True)
    parser.add_argument("--host", default="")
    parser.add_argument("--max-projects", type=int, default=25)
    parser.add_argument("--max-runs-per-project", type=int, default=20)
    parser.add_argument("--max-artifacts-per-run", type=int, default=20)
    parser.add_argument("--max-jobs-per-run", type=int, default=100)
    parser.add_argument("--project-offset", type=int, default=0)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args(argv)
    try:
        result = inventory(args.namespace, args.host, args.max_projects,
                           args.max_runs_per_project, args.max_artifacts_per_run,
                           args.project_offset, args.max_jobs_per_run)
    except (EvidenceError, PROVIDER.ProviderError, OSError) as exc:
        print(f"run evidence inventory failed: {exc}", file=sys.stderr)
        return 2
    rendered = json.dumps(result, indent=2, sort_keys=True) + "\n"
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(rendered, encoding="utf-8")
    else:
        sys.stdout.write(rendered)
    return 1 if result["coverage"] != "complete-for-visible-repositories" else 0


if __name__ == "__main__":
    raise SystemExit(main())
