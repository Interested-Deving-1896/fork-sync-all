#!/usr/bin/env python3
"""Read-only Gitea/Forgejo/Codeberg Actions run, job and artifact metadata inventory."""
from __future__ import annotations

import argparse
import importlib.util
import json
import sys
from pathlib import Path
from typing import Any
from urllib.parse import quote

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location(
    "automation_provider_inventory", ROOT / "scripts" / "automation-provider-inventory.py"
)
if SPEC is None or SPEC.loader is None:
    raise RuntimeError("shared provider inventory module unavailable")
PROVIDER = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(PROVIDER)

PLATFORMS = {"gitea", "forgejo", "codeberg"}
PAGE_SIZE = 50
MAX_PAGES = 100


class EvidenceError(RuntimeError):
    pass


def _integer(value: Any) -> int | None:
    return value if isinstance(value, int) and not isinstance(value, bool) and value >= 0 else None


def _text(value: Any, maximum: int = 2048) -> str | None:
    return value.replace("\x00", "")[:maximum] if isinstance(value, str) else None


def _list_items(payload: Any, key: str) -> list[dict[str, Any]]:
    if isinstance(payload, dict):
        payload = payload.get(key)
    if not isinstance(payload, list) or any(not isinstance(item, dict) for item in payload):
        raise EvidenceError(f"provider returned a malformed {key} collection")
    return payload


def _pages(platform: str, host: str, endpoint: str, key: str,
           limit: int) -> tuple[list[dict[str, Any]], bool]:
    result: list[dict[str, Any]] = []
    for page in range(1, MAX_PAGES + 1):
        separator = "&" if "?" in endpoint else "?"
        payload = PROVIDER.get_json(
            platform, host, f"{endpoint}{separator}limit={PAGE_SIZE}&page={page}"
        )
        batch = _list_items(payload, key)
        remaining = limit - len(result)
        result.extend(batch[:remaining])
        if len(result) >= limit and (len(batch) > remaining or len(batch) == PAGE_SIZE):
            return result, True
        if len(batch) < PAGE_SIZE:
            return result, False
    return result, True


def _repo_path(repository: str) -> str:
    parts = repository.split("/")
    if len(parts) != 2 or not all(parts):
        raise EvidenceError("repository coordinate must be owner/repository")
    return "/".join(quote(part, safe="") for part in parts)


def inventory(namespace: str, platform: str, host: str = "",
              max_projects: int = 25, max_runs_per_project: int = 20,
              max_jobs_per_run: int = 100, max_artifacts_per_run: int = 20,
              project_offset: int = 0) -> dict[str, Any]:
    if platform not in PLATFORMS:
        raise EvidenceError("platform must be gitea, forgejo, or codeberg")
    PROVIDER.validate_scope(platform, host, namespace)
    if min(max_projects, max_runs_per_project, max_jobs_per_run,
           max_artifacts_per_run) < 1 or project_offset < 0:
        raise EvidenceError("inventory limits must be positive and project offset non-negative")
    PROVIDER.verify_namespace(platform, host, namespace)
    all_projects = PROVIDER.project_coordinates(platform, host, namespace, False)
    selected = all_projects[project_offset:project_offset + max_projects]
    partial = project_offset > 0 or project_offset + len(selected) < len(all_projects)
    base = PROVIDER.api_base(platform, host)
    repositories: list[dict[str, Any]] = []
    failures: list[dict[str, str]] = []

    for project in selected:
        repo_partial = False
        try:
            encoded_repo = _repo_path(project)
            runs, run_limit = _pages(
                platform, host, f"{base}/repos/{encoded_repo}/actions/runs",
                "workflow_runs", max_runs_per_project,
            )
            repo_partial |= run_limit
            run_records = []
            for run in runs:
                run_id = _integer(run.get("id"))
                if run_id is None:
                    repo_partial = True
                    continue

                job_error = None
                artifact_error = None
                try:
                    jobs, job_limit = _pages(
                        platform, host,
                        f"{base}/repos/{encoded_repo}/actions/runs/{run_id}/jobs",
                        "jobs", max_jobs_per_run,
                    )
                except (PROVIDER.ProviderError, EvidenceError, OSError) as exc:
                    jobs, job_limit = [], False
                    job_error = str(exc)[:256]
                job_records = []
                for job in jobs:
                    job_id = _integer(job.get("id"))
                    if job_id is None:
                        repo_partial = True
                        continue
                    raw_steps = job.get("steps", [])
                    if not isinstance(raw_steps, list) or any(not isinstance(x, dict) for x in raw_steps):
                        repo_partial = True
                        raw_steps = []
                    steps = [{
                        "number": _integer(step.get("number")),
                        "status": _text(step.get("status"), 64),
                        "conclusion": _text(step.get("conclusion"), 64),
                    } for step in raw_steps]
                    job_records.append({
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
                    artifacts, artifact_limit = _pages(
                        platform, host,
                        f"{base}/repos/{encoded_repo}/actions/runs/{run_id}/artifacts",
                        "artifacts", max_artifacts_per_run,
                    )
                except (PROVIDER.ProviderError, EvidenceError, OSError) as exc:
                    artifacts, artifact_limit = [], False
                    artifact_error = str(exc)[:256]
                artifact_records = []
                for artifact in artifacts:
                    artifact_id = _integer(artifact.get("id"))
                    if artifact_id is None:
                        repo_partial = True
                        continue
                    artifact_records.append({
                        "id": artifact_id,
                        "name": _text(artifact.get("name"), 512),
                        "size_in_bytes": _integer(artifact.get("size_in_bytes")),
                        "expired": artifact.get("expired") if isinstance(artifact.get("expired"), bool) else None,
                        "created_at": _text(artifact.get("created_at"), 64),
                        "expires_at": _text(artifact.get("expires_at"), 64),
                    })
                repo_partial |= artifact_limit or artifact_error is not None

                run_records.append({
                    "id": run_id,
                    "workflow_id": None,
                    "run_number": _integer(run.get("run_number")),
                    "run_attempt": _integer(run.get("run_attempt")),
                    "name": _text(run.get("name") or run.get("display_title"), 512),
                    "path": _text(run.get("path"), 1024),
                    "event": _text(run.get("event"), 128),
                    "status": _text(run.get("status"), 64),
                    "conclusion": _text(run.get("conclusion"), 64),
                    "head_branch": _text(run.get("head_branch"), 512),
                    "head_sha": _text(run.get("head_sha"), 64),
                    "created_at": _text(run.get("created_at"), 64),
                    "updated_at": _text(run.get("updated_at"), 64),
                    "run_started_at": _text(run.get("run_started_at") or run.get("started_at"), 64),
                    "html_url": _text(run.get("html_url"), 2048),
                    "jobs": job_records,
                    "job_coverage": {
                        "complete": not job_limit and job_error is None,
                        "limit_reached": job_limit,
                        "error": job_error,
                    },
                    "artifacts": artifact_records,
                    "artifact_coverage": {
                        "complete": not artifact_limit and artifact_error is None,
                        "limit_reached": artifact_limit,
                        "error": artifact_error,
                    },
                })
            repositories.append({
                "repository": project,
                "runs": run_records,
                "coverage": {"complete": not repo_partial, "run_limit_reached": run_limit},
            })
            partial |= repo_partial
        except (PROVIDER.ProviderError, EvidenceError, OSError) as exc:
            failures.append({
                "repository": project,
                "status": "inaccessible-or-unverified",
                "reason": str(exc)[:256],
            })
            partial = True

    return {
        "schema_version": "1.0",
        "evidence_kind": f"{platform}-actions-run-job-artifact-metadata",
        "provider": platform,
        "namespace": namespace,
        "scope": {
            "repository_count_discovered": len(all_projects),
            "repository_count_selected": len(repositories) + len(failures),
            "repository_limit": max_projects,
            "project_offset": project_offset,
            "run_limit_per_repository": max_runs_per_project,
            "job_limit_per_run": max_jobs_per_run,
            "artifact_limit_per_run": max_artifacts_per_run,
            "page_size": PAGE_SIZE,
        },
        "coverage": "partial" if partial or failures else "complete-for-visible-repositories",
        "repositories": repositories,
        "failures": failures,
        "safety": {
            "read_only": True,
            "provider_writes": False,
            "automation_executed": False,
            "job_logs_downloaded": False,
            "artifact_archives_downloaded": False,
            "artifact_contents_inspected": False,
            "runner_identifiers_collected": False,
            "actor_identities_collected": False,
            "secret_values_collected": False,
            "credentials_serialized": False,
        },
        "limitations": [
            "Collects Actions run, job, step-status and artifact metadata only; logs, traces and artifact archives or contents are never fetched.",
            "Only repositories visible to the supplied read token are discoverable.",
            "Repository, run, job and artifact limits or inaccessible/unsupported API responses produce partial coverage.",
            "Gitea, Forgejo and Codeberg Actions API availability and response details vary by server version; unsupported endpoints remain explicit partial evidence.",
            "Provider run conclusions are observations, not independent attestations of execution correctness or artifact trust.",
            "The collector does not infer workflow-to-asset execution links; reconciliation requires an exact repository revision and workflow path.",
        ],
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--platform", choices=sorted(PLATFORMS), required=True)
    parser.add_argument("--namespace", required=True)
    parser.add_argument("--host", default="")
    parser.add_argument("--max-projects", type=int, default=25)
    parser.add_argument("--max-runs-per-project", type=int, default=20)
    parser.add_argument("--max-jobs-per-run", type=int, default=100)
    parser.add_argument("--max-artifacts-per-run", type=int, default=20)
    parser.add_argument("--project-offset", type=int, default=0)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args(argv)
    try:
        result = inventory(
            args.namespace, args.platform, args.host, args.max_projects,
            args.max_runs_per_project, args.max_jobs_per_run,
            args.max_artifacts_per_run, args.project_offset,
        )
    except (EvidenceError, PROVIDER.ProviderError, OSError) as exc:
        print(f"{args.platform} Actions evidence inventory failed: {exc}", file=sys.stderr)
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
