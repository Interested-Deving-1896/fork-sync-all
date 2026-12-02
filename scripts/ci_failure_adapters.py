"""Pure payload adapters for GitHub Actions and GitLab CI evidence.

Network transport, pagination, authentication, and retries belong to provider
clients. These functions only map already-fetched payloads into the canonical
record envelope and preserve incomplete/unavailable transport states.
"""
from __future__ import annotations
from typing import Any

def adapt_github_run(run: dict[str, Any] | None, jobs: list[dict[str, Any]] | None = None,
                     *, project: str, transport_status: str = "available") -> list[dict[str, Any]]:
    if run is None:
        return [{"provider":"github","project":project,"transport_status":"unavailable",
                 "evidence_complete":False,"failure_message":"workflow run payload unavailable"}]
    jobs = jobs or []
    records = []
    for job in jobs:
        records.append({
            "provider":"github","project":project,
            "pipeline_id":run.get("id"),"job_id":job.get("id"),"attempt":run.get("run_attempt") or 1,
            "commit_sha":run.get("head_sha") or (run.get("head_commit") or {}).get("id",""),
            "ref":run.get("head_branch") or (run.get("head_repository") or {}).get("default_branch",""),
            "status":job.get("status") or run.get("status"),
            "conclusion":job.get("conclusion") or run.get("conclusion"),
            "job_name":job.get("name",""),"source_url":job.get("html_url") or run.get("html_url",""),
            "failure_message":job.get("failure_reason") or "",
            "logs_excerpt":job.get("logs_excerpt") or "",
            "transport_status":transport_status,
            "evidence_complete":transport_status == "available" and bool(job.get("logs_available", False)),
            "observed_at":job.get("completed_at") or run.get("updated_at") or "",
        })
    if not records:
        records.append({
            "provider":"github","project":project,"pipeline_id":run.get("id"),"attempt":run.get("run_attempt") or 1,
            "commit_sha":run.get("head_sha",""),"ref":run.get("head_branch",""),
            "status":run.get("status","unknown"),"conclusion":run.get("conclusion",""),
            "source_url":run.get("html_url",""),"transport_status":transport_status,
            "evidence_complete":False,"failure_message":"workflow jobs unavailable or empty",
        })
    return records

def adapt_gitlab_pipeline(pipeline: dict[str, Any] | None, jobs: list[dict[str, Any]] | None = None,
                          *, project: str, transport_status: str = "available") -> list[dict[str, Any]]:
    if pipeline is None:
        return [{"provider":"gitlab","project":project,"transport_status":"unavailable",
                 "evidence_complete":False,"failure_message":"pipeline payload unavailable"}]
    jobs = jobs or []
    records = []
    for job in jobs:
        records.append({
            "provider":"gitlab","project":project,
            "pipeline_id":pipeline.get("id"),"job_id":job.get("id"),"retried":bool(job.get("retried", False)),
            "commit_sha":pipeline.get("sha",""),"ref":pipeline.get("ref",""),
            "status":job.get("status") or pipeline.get("status"),
            "conclusion":job.get("status") or pipeline.get("status"),
            "job_name":job.get("name",""),"step_name":job.get("stage",""),
            "source_url":job.get("web_url") or pipeline.get("web_url",""),
            "failure_message":job.get("failure_reason") or "",
            "logs_excerpt":job.get("logs_excerpt") or "",
            "transport_status":transport_status,
            "evidence_complete":transport_status == "available" and bool(job.get("trace_available", False)),
            "observed_at":job.get("finished_at") or pipeline.get("updated_at") or "",
        })
    if not records:
        records.append({
            "provider":"gitlab","project":project,"pipeline_id":pipeline.get("id"),
            "commit_sha":pipeline.get("sha",""),"ref":pipeline.get("ref",""),
            "status":pipeline.get("status","unknown"),"conclusion":pipeline.get("status",""),
            "source_url":pipeline.get("web_url",""),"transport_status":transport_status,
            "evidence_complete":False,"failure_message":"pipeline jobs unavailable or empty",
        })
    return records
