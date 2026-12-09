#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Collect read-only GitHub Actions workflow-run/job evidence for one exact SHA.

This complements Check Runs and legacy Commit Statuses. It preserves workflow
run/job identity and attempt metadata and fails closed on incomplete pagination.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import sys
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs, urlencode, urlparse, urlunparse
from urllib.request import Request, urlopen

API_ROOT = "https://api.github.com"
SHA_RE = re.compile(r"^(?:[0-9a-fA-F]{40}|[0-9a-fA-F]{64})$")
NEXT_RE = re.compile(r'<([^>]+)>\s*;\s*rel="next"')


class CollectionError(RuntimeError):
    """Workflow evidence could not be proven complete."""


def github_api_get(url: str, token: str) -> tuple[dict, dict]:
    request = Request(url, headers={
        "Accept": "application/vnd.github+json",
        "Authorization": f"Bearer {token}",
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": "Fork-Sync-All-Workflow-Evidence-Collector",
    })
    try:
        with urlopen(request, timeout=30) as response:
            return json.loads(response.read().decode("utf-8")), dict(response.headers.items())
    except HTTPError as exc:
        raise CollectionError(f"GitHub API returned HTTP {exc.code}") from exc
    except (URLError, TimeoutError, json.JSONDecodeError, UnicodeDecodeError) as exc:
        raise CollectionError(f"GitHub API request failed: {type(exc).__name__}") from exc


def _header(headers: dict, name: str) -> str:
    return next((str(v) for k, v in headers.items() if k.lower() == name.lower()), "")


def collect_pages(path: str, token: str, *, api_get=github_api_get,
                  max_pages: int = 100) -> tuple[list, int]:
    parsed_path = urlparse(path)
    query = parse_qs(parsed_path.query)
    query.update({"per_page": ["100"], "page": ["1"]})
    url = urlunparse(parsed_path._replace(query=urlencode(query, doseq=True)))
    if not url.startswith("https://"):
        url = API_ROOT + url
    expected = urlparse(url)
    expected_query = parse_qs(expected.query)
    invariant_query = {key: value for key, value in expected_query.items()
                       if key not in {"per_page", "page"}}
    records, pages, expected_total = [], 0, None
    while url:
        if pages >= max_pages:
            raise CollectionError("pagination page limit reached before completion")
        parsed = urlparse(url)
        if parsed.scheme != "https" or parsed.netloc != "api.github.com" or parsed.path != expected.path:
            raise CollectionError("GitHub returned an unsafe or unexpected pagination URL")
        params = parse_qs(parsed.query)
        if params.get("per_page") != ["100"] or params.get("page") != [str(pages + 1)]:
            raise CollectionError("GitHub returned non-sequential pagination")
        if {key: value for key, value in params.items()
                if key not in {"per_page", "page"}} != invariant_query:
            raise CollectionError("GitHub changed workflow-run/job query parameters during pagination")
        payload, headers = api_get(url, token)
        if not isinstance(payload, dict):
            raise CollectionError("malformed GitHub collection response")
        items = payload.get("workflow_runs") if expected.path.endswith("/actions/runs") else payload.get("jobs")
        total = payload.get("total_count")
        if not isinstance(items, list) or any(not isinstance(item, dict) for item in items):
            raise CollectionError("malformed workflow-run/job records")
        if not isinstance(total, int) or isinstance(total, bool) or total < 0:
            raise CollectionError("workflow-run/job response is missing a valid total_count")
        if expected_total is None:
            expected_total = total
        elif total != expected_total:
            raise CollectionError("workflow-run/job total_count changed during pagination")
        records.extend(items)
        pages += 1
        link = NEXT_RE.search(_header(headers, "Link"))
        url = link.group(1) if link else ""
    if expected_total is None or len(records) != expected_total:
        raise CollectionError("workflow-run/job pagination ended before total_count was collected")
    ids = [item.get("id") for item in records]
    if any(not isinstance(value, (int, str)) or isinstance(value, bool) or not str(value)
           for value in ids):
        raise CollectionError("workflow-run/job collection contains a missing or invalid native ID")
    if len(ids) != len(set(ids)):
        raise CollectionError("workflow-run/job collection contains duplicate native IDs")
    return records, pages


def _run_check(run: dict) -> dict:
    run_id = run.get("id")
    return {
        "name": f"workflow:{run.get('name') or 'unnamed'}#{run_id}",
        "head_sha": run.get("head_sha"),
        "status": run.get("status") or "unknown",
        "conclusion": run.get("conclusion"),
        "source": "github.workflow_run",
        "id": run_id,
        "run_id": run_id,
        "attempt": run.get("run_attempt") or 1,
        "started_at": run.get("run_started_at"),
        "completed_at": run.get("updated_at") if run.get("status") == "completed" else None,
        "updated_at": run.get("updated_at") or run.get("created_at"),
        "target_url": run.get("html_url"),
        "workflow_name": run.get("name"),
        "workflow_id": run.get("workflow_id"),
        "workflow_run_number": run.get("run_number"),
        "workflow_run_attempt": run.get("run_attempt"),
        "event": run.get("event"),
        "head_branch": run.get("head_branch"),
    }


def _job(item: dict, run: dict) -> dict:
    return {
        "name": item.get("name") or "(unnamed GitHub Actions job)",
        "head_sha": item.get("head_sha"),
        "status": item.get("status") or "unknown",
        "conclusion": item.get("conclusion"),
        "source": "github.workflow_job",
        "id": item.get("id"),
        "run_id": item.get("run_id") or run.get("id"),
        "attempt": item.get("run_attempt") or run.get("run_attempt") or 1,
        "started_at": item.get("started_at"),
        "completed_at": item.get("completed_at"),
        "updated_at": item.get("completed_at") or item.get("started_at"),
        "target_url": item.get("html_url"),
        "workflow_name": item.get("workflow_name") or run.get("name"),
        "workflow_id": run.get("workflow_id"),
        "workflow_run_number": run.get("run_number"),
        "workflow_run_attempt": item.get("run_attempt") or run.get("run_attempt"),
        "workflow_run_url": item.get("run_url") or run.get("html_url"),
        "runner_name": item.get("runner_name"),
        "runner_group_name": item.get("runner_group_name"),
        "labels": item.get("labels") if isinstance(item.get("labels"), list) else [],
        "check_run_url": item.get("check_run_url"),
    }


def collect_evidence(*, repository: str, commit_sha: str, token: str, policy: dict,
                     api_get=github_api_get, observed_at: str | None = None) -> dict:
    if not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", repository):
        raise CollectionError("repository must be owner/name")
    if not SHA_RE.fullmatch(commit_sha):
        raise CollectionError("commit_sha must be a full 40- or 64-character hexadecimal SHA")
    commit_sha = commit_sha.lower()
    if not token:
        raise CollectionError("GitHub token is required via GH_TOKEN or GITHUB_TOKEN")
    if not isinstance(policy, dict):
        raise CollectionError("policy must be a JSON object")
    required, max_age = policy.get("required_checks"), policy.get("max_age_seconds")
    if not isinstance(required, list) or not required or any(not isinstance(x, str) or not x for x in required):
        raise CollectionError("policy.required_checks must be a non-empty list of check names")
    if len(set(required)) != len(required):
        raise CollectionError("policy.required_checks must not contain duplicates")
    if not isinstance(max_age, int) or isinstance(max_age, bool) or max_age < 0:
        raise CollectionError("policy.max_age_seconds must be a non-negative integer")

    runs, checks, sources = [], [], []
    run_path = f"/repos/{repository}/actions/runs?head_sha={commit_sha}"
    try:
        runs, pages = collect_pages(run_path, token, api_get=api_get)
        if any(run.get("head_sha") != commit_sha for run in runs):
            raise CollectionError("workflow-run response contains a missing or different commit SHA")
        checks.extend(_run_check(run) for run in runs)
        sources.append({"source": "github.workflow_runs", "complete": True,
                        "records_count": len(runs), "pages": pages})
    except CollectionError as exc:
        sources.append({"source": "github.workflow_runs", "complete": False,
                        "records_count": 0, "pages": 0, "error": str(exc)})
        runs = []

    for run in runs:
        run_id = run.get("id")
        if not isinstance(run_id, int) or isinstance(run_id, bool):
            sources.append({"source": "github.workflow_jobs", "complete": False,
                            "records_count": 0, "pages": 0,
                            "error": "workflow-run record is missing a valid numeric ID"})
            continue
        try:
            jobs, pages = collect_pages(
                f"/repos/{repository}/actions/runs/{run_id}/jobs?filter=all",
                token, api_get=api_get)
            normalized = [_job(job, run) for job in jobs]
            if any(not isinstance(job.get("head_sha"), str) or job["head_sha"] != commit_sha
                   or job.get("run_id") != run_id
                   for job in normalized):
                raise CollectionError("workflow job has a missing or different commit SHA or run ID")
            checks.extend(normalized)
            sources.append({"source": f"github.workflow_jobs:{run_id}", "complete": True,
                            "records_count": len(jobs), "pages": pages})
        except CollectionError as exc:
            sources.append({"source": f"github.workflow_jobs:{run_id}", "complete": False,
                            "records_count": 0, "pages": 0, "error": str(exc)})

    complete = bool(sources) and all(source["complete"] for source in sources)
    return {
        "schema_version": "1.0",
        "repository": {"provider": "github", "full_name": repository},
        "commit_sha": commit_sha,
        "observation": {
            "complete": complete,
            "observed_at": observed_at or datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
            "sources": sources,
        },
        "policy": {
            "required_checks": required,
            "allowed_neutral_checks": policy.get("allowed_neutral_checks", []),
            "max_age_seconds": max_age,
        },
        "checks": checks,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repository", required=True, help="GitHub owner/name")
    parser.add_argument("--commit-sha", required=True, help="full commit SHA")
    parser.add_argument("--policy", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    token = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN") or ""
    try:
        policy = json.loads(args.policy.read_text(encoding="utf-8"))
        evidence = collect_evidence(repository=args.repository, commit_sha=args.commit_sha,
                                    token=token, policy=policy)
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(evidence, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    except (OSError, json.JSONDecodeError, CollectionError) as exc:
        print(f"[fsa-workflow-evidence][blocked] {exc}", file=sys.stderr)
        return 2
    print(f"[fsa-workflow-evidence] evidence written to {args.output}; complete={evidence['observation']['complete']}")
    return 0 if evidence["observation"]["complete"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
