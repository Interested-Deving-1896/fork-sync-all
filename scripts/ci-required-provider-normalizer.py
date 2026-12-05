#!/usr/bin/env python3
"""Normalize captured GitHub/GitLab CI evidence for the CI Required evaluator.

This module is deliberately offline: API transport and policy retrieval belong to
provider adapters. It preserves native IDs, timestamps, duplicate contexts, and
the SHA supplied by each record so the evaluator can reject stale/missing data.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Mapping


def _items(value: Any, key: str | None = None) -> list[dict[str, Any]]:
    if isinstance(value, list):
        source = value
    elif isinstance(value, dict) and key and isinstance(value.get(key), list):
        source = value[key]
    else:
        return []
    return [item for item in source if isinstance(item, dict)]


def github_required_checks(protection: Mapping[str, Any]) -> tuple[list[str], bool, list[str]]:
    """Extract branch-protection required contexts only from a successful policy read."""
    errors: list[str] = []
    if not isinstance(protection, Mapping):
        return [], False, ["required-check policy response is not an object"]
    if protection.get("_retrieval_ok") is not True:
        return [], False, ["required-check policy was not successfully retrieved"]
    required = protection.get("required_status_checks")
    if not isinstance(required, Mapping):
        return [], False, ["required_status_checks is absent or inaccessible"]
    names: set[str] = set()
    contexts = required.get("contexts", [])
    checks = required.get("checks", [])
    if contexts is not None:
        if not isinstance(contexts, list):
            errors.append("required status contexts are malformed")
        else:
            names.update(str(x).strip() for x in contexts if isinstance(x, str) and x.strip())
    if checks is not None:
        if not isinstance(checks, list):
            errors.append("required status checks are malformed")
        else:
            for item in checks:
                if isinstance(item, dict) and isinstance(item.get("context"), str) and item["context"].strip():
                    names.add(item["context"].strip())
                else:
                    errors.append("required status check entry has no valid context")
    return sorted(names), not errors, errors


def normalize_github(
    repository: str,
    ref: str,
    expected_sha: str,
    check_runs: Any,
    statuses: Any,
    protection: Mapping[str, Any] | None,
    *,
    check_runs_complete: bool,
    statuses_complete: bool,
) -> dict[str, Any]:
    records: list[dict[str, Any]] = []
    for item in _items(check_runs, "check_runs"):
        records.append({
            "source": "check_run",
            "name": item.get("name") or "",
            "head_sha": item.get("head_sha"),
            "status": item.get("status"),
            "conclusion": item.get("conclusion"),
            "provider_id": item.get("id"),
            "external_id": item.get("external_id"),
            "app_id": (item.get("app") or {}).get("id") if isinstance(item.get("app"), dict) else None,
            "started_at": item.get("started_at"),
            "completed_at": item.get("completed_at"),
            "html_url": item.get("html_url"),
        })
    for item in _items(statuses):
        records.append({
            "source": "status",
            "name": item.get("context") or "",
            "sha": item.get("sha"),
            "state": item.get("state"),
            "provider_id": item.get("id"),
            "creator": (item.get("creator") or {}).get("login") if isinstance(item.get("creator"), dict) else None,
            "created_at": item.get("created_at"),
            "updated_at": item.get("updated_at"),
            "target_url": item.get("target_url"),
        })
    for record in records:
        record["repository"] = repository
        record["ref"] = ref
    required, policy_ok, policy_errors = github_required_checks(protection or {})
    complete = check_runs_complete and statuses_complete
    errors = policy_errors + ([] if check_runs_complete else ["check-run pagination/retrieval incomplete"])
    errors += [] if statuses_complete else ["commit-status pagination/retrieval incomplete"]
    return {
        "schema_version": "1",
        "provider": "github",
        "repository": repository,
        "ref": ref,
        "expected_sha": expected_sha,
        "required_checks": required,
        "policy_available": policy_ok and bool(required),
        "evidence_complete": complete,
        "pagination_complete": complete,
        "retrieval_errors": errors,
        "records": records,
        "limitations": [
            "Branch protection is not a complete substitute for repository ruleset evaluation.",
            "A missing or unreadable policy is inconclusive; no required checks are inferred.",
            "Records retain their provider-reported SHA for exact-head evaluation.",
        ],
    }


def _gitlab_evaluator_state(value: Any) -> str:
    """Map GitLab terminal/running states onto evaluator vocabulary without guessing."""
    state = str(value or "").lower()
    if state == "success":
        return "success"
    if state in {"failed", "failure"}:
        return "failure"
    if state in {"canceled", "cancelled"}:
        return "error"
    if state in {"created", "waiting_for_resource", "preparing", "pending", "running", "scheduled", "manual"}:
        return "pending"
    return state


def normalize_gitlab(
    repository: str,
    ref: str,
    expected_sha: str,
    pipelines: Any,
    pipeline_jobs: Mapping[str, Any],
    commit_statuses: Any,
    *,
    pipelines_complete: bool,
    jobs_complete: bool,
    statuses_complete: bool,
) -> dict[str, Any]:
    """Normalize GitLab pipeline/job/status evidence; policy remains unknown.

    GitLab protected-branch metadata is not equivalent to a required-check
    policy. This normalizer therefore never invents required checks for GitLab.
    """
    records: list[dict[str, Any]] = []
    for pipeline in _items(pipelines):
        pipeline_id = str(pipeline.get("id", ""))
        pipeline_sha = pipeline.get("sha") or pipeline.get("commit", {}).get("id") if isinstance(pipeline.get("commit"), dict) else pipeline.get("sha")
        records.append({
            "source": "status",
            "provider_source": "gitlab_pipeline",
            "name": f"pipeline:{pipeline_id}" if pipeline_id else "pipeline",
            "sha": pipeline_sha,
            "state": _gitlab_evaluator_state(pipeline.get("status")),
            "provider_status": pipeline.get("status"),
            "provider_id": pipeline.get("id"),
            "ref": pipeline.get("ref"),
            "created_at": pipeline.get("created_at"),
            "updated_at": pipeline.get("updated_at"),
            "web_url": pipeline.get("web_url"),
        })
        jobs_payload = pipeline_jobs.get(pipeline_id, [])
        for job in _items(jobs_payload):
            records.append({
                "source": "status",
                "provider_source": "gitlab_job",
                "name": job.get("name") or "",
                "sha": pipeline_sha,
                "state": _gitlab_evaluator_state(job.get("status")),
                "provider_status": job.get("status"),
                "provider_id": job.get("id"),
                "pipeline_id": pipeline.get("id"),
                "stage": job.get("stage"),
                "started_at": job.get("started_at"),
                "finished_at": job.get("finished_at"),
                "web_url": job.get("web_url"),
            })
    for status in _items(commit_statuses):
        records.append({
            "source": "status",
            "provider_source": "gitlab_commit_status",
            "name": status.get("name") or status.get("context") or "",
            "sha": status.get("sha"),
            "state": _gitlab_evaluator_state(status.get("status") or status.get("state")),
            "provider_status": status.get("status") or status.get("state"),
            "provider_id": status.get("id"),
            "created_at": status.get("created_at"),
            "target_url": status.get("target_url"),
        })
    for record in records:
        record["repository"] = repository
        record["ref"] = ref
    complete = pipelines_complete and jobs_complete and statuses_complete
    errors = []
    if not pipelines_complete:
        errors.append("pipeline pagination/retrieval incomplete")
    if not jobs_complete:
        errors.append("pipeline-job pagination/retrieval incomplete")
    if not statuses_complete:
        errors.append("commit-status pagination/retrieval incomplete")
    return {
        "schema_version": "1",
        "provider": "gitlab",
        "repository": repository,
        "ref": ref,
        "expected_sha": expected_sha,
        "required_checks": [],
        "policy_available": False,
        "evidence_complete": complete,
        "pagination_complete": complete,
        "retrieval_errors": errors + ["GitLab required-check policy source is not established by this adapter contract"],
        "records": records,
        "limitations": [
            "Protected-branch settings do not establish a required CI-check list.",
            "No required-check policy is inferred; evaluation remains inconclusive until an authoritative policy source is implemented.",
            "Pipeline/job evidence is retained with pipeline SHA and provider-native identifiers.",
        ],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", help="JSON capture with provider, repository, ref, expected_sha and provider payloads")
    parser.add_argument("--output")
    args = parser.parse_args()
    try:
        data = json.loads(Path(args.input).read_text(encoding="utf-8"))
        common = (data["repository"], data["ref"], data["expected_sha"])
        if data.get("provider") == "github":
            result = normalize_github(
                *common, data.get("check_runs"), data.get("statuses"), data.get("protection"),
                check_runs_complete=data.get("check_runs_complete") is True,
                statuses_complete=data.get("statuses_complete") is True,
            )
        elif data.get("provider") == "gitlab":
            result = normalize_gitlab(
                *common, data.get("pipelines"), data.get("pipeline_jobs", {}),
                data.get("commit_statuses"),
                pipelines_complete=data.get("pipelines_complete") is True,
                jobs_complete=data.get("jobs_complete") is True,
                statuses_complete=data.get("statuses_complete") is True,
            )
        else:
            raise ValueError("provider must be github or gitlab")
        rendered = json.dumps(result, indent=2, sort_keys=True) + "\n"
        if args.output:
            Path(args.output).write_text(rendered, encoding="utf-8")
        else:
            sys.stdout.write(rendered)
    except (OSError, KeyError, TypeError, ValueError, json.JSONDecodeError) as exc:
        print(f"ci-required-provider-normalizer: rejected: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
