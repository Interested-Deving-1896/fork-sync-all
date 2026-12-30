#!/usr/bin/env python3
"""Read-only GitLab pipeline, job and artifact metadata inventory."""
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
MAX_ARTIFACTS_PER_JOB = 100


class EvidenceError(RuntimeError):
    pass


def _list_items(payload: Any) -> list[dict[str, Any]]:
    if not isinstance(payload, list) or any(not isinstance(item, dict) for item in payload):
        raise EvidenceError("GitLab returned a malformed pipeline/job collection")
    return payload


def _pages(host: str, endpoint: str, limit: int) -> tuple[list[dict[str, Any]], bool]:
    result: list[dict[str, Any]] = []
    for page in range(1, MAX_PAGES + 1):
        separator = "&" if "?" in endpoint else "?"
        payload = PROVIDER.get_json(
            "gitlab", host, f"{endpoint}{separator}per_page={PAGE_SIZE}&page={page}"
        )
        batch = _list_items(payload)
        remaining = limit - len(result)
        result.extend(batch[:remaining])
        if len(result) >= limit and (len(batch) > remaining or len(batch) == PAGE_SIZE):
            return result, True
        if len(batch) < PAGE_SIZE:
            return result, False
    return result, True


def _integer(value: Any) -> int | None:
    return value if isinstance(value, int) and not isinstance(value, bool) and value >= 0 else None


def _number(value: Any) -> int | float | None:
    if isinstance(value, (int, float)) and not isinstance(value, bool) and value >= 0:
        return value
    return None


def _text(value: Any, maximum: int = 2048) -> str | None:
    return value.replace("\x00", "")[:maximum] if isinstance(value, str) else None


def _artifact_file(value: Any) -> dict[str, Any] | None:
    if not isinstance(value, dict):
        return None
    return {
        "filename": _text(value.get("filename"), 512),
        "size": _integer(value.get("size")),
    }


def inventory(namespace: str, host: str = "", include_subgroups: bool = False,
              max_projects: int = 25, max_pipelines_per_project: int = 20,
              max_jobs_per_pipeline: int = 20, project_offset: int = 0) -> dict[str, Any]:
    PROVIDER.validate_scope("gitlab", host, namespace)
    if min(max_projects, max_pipelines_per_project, max_jobs_per_pipeline) < 1 or project_offset < 0:
        raise EvidenceError("inventory limits must be positive and project offset non-negative")
    PROVIDER.verify_namespace("gitlab", host, namespace)
    all_projects = PROVIDER.project_coordinates("gitlab", host, namespace, include_subgroups)
    selected = all_projects[project_offset:project_offset + max_projects]
    partial = project_offset > 0 or project_offset + len(selected) < len(all_projects)
    base = PROVIDER.api_base("gitlab", host)
    repositories: list[dict[str, Any]] = []
    failures: list[dict[str, str]] = []

    for project in selected:
        project_partial = False
        encoded = PROVIDER.encode_path(project)
        try:
            pipelines, pipeline_limit = _pages(
                host, f"{base}/projects/{encoded}/pipelines", max_pipelines_per_project
            )
            project_partial |= pipeline_limit
            pipeline_records = []
            for pipeline in pipelines:
                pipeline_id = _integer(pipeline.get("id"))
                if pipeline_id is None:
                    project_partial = True
                    continue
                job_error = None
                try:
                    jobs, job_limit = _pages(
                        host,
                        f"{base}/projects/{encoded}/pipelines/{pipeline_id}/jobs",
                        max_jobs_per_pipeline,
                    )
                except (PROVIDER.ProviderError, EvidenceError, OSError) as exc:
                    jobs, job_limit = [], False
                    job_error = str(exc)[:256]
                job_records = []
                for job in jobs:
                    artifacts_raw = job.get("artifacts", [])
                    if not isinstance(artifacts_raw, list) or any(not isinstance(item, dict) for item in artifacts_raw):
                        project_partial = True
                        artifacts_raw = []
                    artifacts = [{
                        "file_type": _text(item.get("file_type"), 128),
                        "filename": _text(item.get("filename"), 512),
                        "size": _integer(item.get("size")),
                        "file_format": _text(item.get("file_format"), 128),
                    } for item in artifacts_raw[:MAX_ARTIFACTS_PER_JOB]]
                    artifacts_truncated = len(artifacts_raw) > MAX_ARTIFACTS_PER_JOB
                    project_partial |= artifacts_truncated
                    runner = job.get("runner")
                    runner_assigned = True if isinstance(runner, dict) else (
                        False if "runner" in job and runner is None else None
                    )
                    job_records.append({
                        "id": _integer(job.get("id")),
                        "runner_assigned": runner_assigned,
                        "name": _text(job.get("name"), 512),
                        "stage": _text(job.get("stage"), 256),
                        "status": _text(job.get("status"), 64),
                        "failure_reason": _text(job.get("failure_reason"), 256),
                        "created_at": _text(job.get("created_at"), 64),
                        "started_at": _text(job.get("started_at"), 64),
                        "finished_at": _text(job.get("finished_at"), 64),
                        "duration": _number(job.get("duration")),
                        "queued_duration": _number(job.get("queued_duration")),
                        "web_url": _text(job.get("web_url"), 2048),
                        "artifacts_file": _artifact_file(job.get("artifacts_file")),
                        "artifacts": artifacts,
                        "artifact_limit_reached": artifacts_truncated,
                    })
                    if job_records[-1]["id"] is None:
                        project_partial = True
                project_partial |= job_limit or job_error is not None
                pipeline_records.append({
                    "id": pipeline_id,
                    "iid": _integer(pipeline.get("iid")),
                    "project_id": _integer(pipeline.get("project_id")),
                    "sha": _text(pipeline.get("sha"), 64),
                    "ref": _text(pipeline.get("ref"), 512),
                    "status": _text(pipeline.get("status"), 64),
                    "source": _text(pipeline.get("source"), 128),
                    "created_at": _text(pipeline.get("created_at"), 64),
                    "updated_at": _text(pipeline.get("updated_at"), 64),
                    "started_at": _text(pipeline.get("started_at"), 64),
                    "finished_at": _text(pipeline.get("finished_at"), 64),
                    "duration": _number(pipeline.get("duration")),
                    "queued_duration": _number(pipeline.get("queued_duration")),
                    "web_url": _text(pipeline.get("web_url"), 2048),
                    "jobs": job_records,
                    "job_coverage": {
                        "complete": not job_limit and job_error is None,
                        "limit_reached": job_limit,
                        "error": job_error,
                    },
                })
            repositories.append({
                "repository": project,
                "pipelines": pipeline_records,
                "coverage": {
                    "complete": not project_partial,
                    "pipeline_limit_reached": pipeline_limit,
                },
            })
            partial |= project_partial
        except (PROVIDER.ProviderError, EvidenceError, OSError) as exc:
            failures.append({
                "repository": project,
                "status": "inaccessible-or-unverified",
                "reason": str(exc)[:256],
            })
            partial = True

    return {
        "schema_version": "1.0",
        "evidence_kind": "gitlab-pipeline-job-artifact-metadata",
        "provider": "gitlab",
        "namespace": namespace,
        "scope": {
            "repository_count_discovered": len(all_projects),
            "repository_count_selected": len(repositories) + len(failures),
            "repository_limit": max_projects,
            "project_offset": project_offset,
            "include_subgroups": include_subgroups,
            "pipeline_limit_per_repository": max_pipelines_per_project,
            "job_limit_per_pipeline": max_jobs_per_pipeline,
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
            "pipeline_variables_collected": False,
            "secret_values_collected": False,
            "credentials_serialized": False,
        },
        "limitations": [
            "Collects GitLab pipeline/job and artifact metadata only; job logs, traces, artifact archives and artifact contents are not fetched.",
            "Only projects visible to the supplied read token are discoverable.",
            "Repository, pipeline, job and artifact limits or inaccessible API responses produce partial coverage.",
            "Pipeline and job statuses are observed provider metadata, not independent attestation of correctness or artifact trust.",
            "GitHub Actions run evidence is collected by the separate GitHub-specific adapter.",
        ],
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--namespace", required=True)
    parser.add_argument("--host", default="")
    parser.add_argument("--include-subgroups", action="store_true")
    parser.add_argument("--max-projects", type=int, default=25)
    parser.add_argument("--max-pipelines-per-project", type=int, default=20)
    parser.add_argument("--max-jobs-per-pipeline", type=int, default=20)
    parser.add_argument("--project-offset", type=int, default=0)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args(argv)
    try:
        result = inventory(
            args.namespace, args.host, args.include_subgroups, args.max_projects,
            args.max_pipelines_per_project, args.max_jobs_per_pipeline, args.project_offset,
        )
    except (EvidenceError, PROVIDER.ProviderError, OSError) as exc:
        print(f"GitLab run evidence inventory failed: {exc}", file=sys.stderr)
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
