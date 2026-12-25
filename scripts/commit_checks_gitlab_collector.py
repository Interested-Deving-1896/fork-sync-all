#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Collect read-only GitLab commit status, pipeline, and job evidence."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import sys
from urllib.error import HTTPError, URLError
from urllib.parse import quote, parse_qs, urlencode, urlparse, urlunparse
from urllib.request import Request, urlopen

API_ROOT = "https://gitlab.com/api/v4"
SHA_RE = re.compile(r"^(?:[0-9a-fA-F]{40}|[0-9a-fA-F]{64})$")
NEXT_RE = re.compile(r'<([^>]+)>\s*;\s*rel="next"')


class CollectionError(RuntimeError):
    """GitLab evidence could not be proven complete."""


def gitlab_api_get(url: str, token: str) -> tuple[object, dict]:
    request = Request(url, headers={"Accept": "application/json", "PRIVATE-TOKEN": token,
                                    "User-Agent": "Fork-Sync-All-Commit-Checks-Collector"})
    try:
        with urlopen(request, timeout=30) as response:
            return json.loads(response.read().decode("utf-8")), dict(response.headers.items())
    except HTTPError as exc:
        raise CollectionError(f"GitLab API returned HTTP {exc.code}") from exc
    except (URLError, TimeoutError, json.JSONDecodeError, UnicodeDecodeError) as exc:
        raise CollectionError(f"GitLab API request failed: {type(exc).__name__}") from exc


def _header(headers: dict, name: str) -> str:
    return next((str(v) for k, v in headers.items() if k.lower() == name.lower()), "")


def _next_url(url: str, headers: dict) -> str | None:
    match = NEXT_RE.search(_header(headers, "Link"))
    if match:
        return match.group(1)
    page = _header(headers, "X-Next-Page").strip()
    if page:
        parsed = urlparse(url)
        query = parse_qs(parsed.query)
        query["page"] = [page]
        return urlunparse(parsed._replace(query=urlencode(query, doseq=True)))
    return None


def collect_pages(path: str, token: str, *, api_get=gitlab_api_get, max_pages: int = 100) -> tuple[list, int]:
    parsed_path = urlparse(path)
    query = parse_qs(parsed_path.query)
    query.update({"per_page": ["100"], "page": ["1"]})
    url = urlunparse(parsed_path._replace(query=urlencode(query, doseq=True)))
    if not url.startswith("https://"):
        url = API_ROOT + url
    expected = urlparse(url)
    records, pages = [], 0
    while url:
        if pages >= max_pages:
            raise CollectionError("pagination page limit reached before completion")
        parsed = urlparse(url)
        if parsed.scheme != "https" or parsed.netloc != "gitlab.com" or parsed.path != expected.path:
            raise CollectionError("GitLab returned an unsafe or unexpected pagination URL")
        query = parse_qs(parsed.query)
        if query.get("per_page") != ["100"] or query.get("page") != [str(pages + 1)]:
            raise CollectionError("GitLab returned non-sequential pagination")
        payload, headers = api_get(url, token)
        if not isinstance(payload, list) or any(not isinstance(item, dict) for item in payload):
            raise CollectionError("malformed GitLab collection response")
        records.extend(payload)
        pages += 1
        url = _next_url(url, headers) or ""
    return records, pages


def _status(item: dict, commit_sha: str) -> dict:
    result = {
        "name": item.get("name") or "(unnamed GitLab commit status)",
        "head_sha": item.get("sha"),
        "status": item.get("status") or "unknown",
        "source": "gitlab.commit_status",
        "id": item.get("id"),
        "run_id": item.get("pipeline_id") or item.get("id"),
        "attempt": 0,
        "updated_at": item.get("finished_at") or item.get("started_at") or item.get("created_at"),
        "target_url": item.get("target_url") or item.get("web_url"),
        "stage": item.get("stage"),
        "allow_failure": item.get("allow_failure"),
    }
    return {k: v for k, v in result.items() if v is not None}


def _job(item: dict, commit_sha: str) -> dict:
    commit = item.get("commit") or {}
    pipeline = item.get("pipeline") or {}
    result = {
        "name": item.get("name") or "(unnamed GitLab job)",
        "head_sha": commit.get("id"),
        "status": item.get("status") or "unknown",
        "conclusion": item.get("status") if item.get("status") in {"success", "failed", "canceled", "skipped"} else None,
        "source": "gitlab.pipeline_job",
        "id": item.get("id"),
        "run_id": pipeline.get("id"),
        "attempt": item.get("retry_count"),
        "retried": item.get("retried"),
        "started_at": item.get("started_at"),
        "completed_at": item.get("finished_at"),
        "updated_at": item.get("finished_at") or item.get("started_at") or item.get("created_at"),
        "target_url": item.get("web_url"),
        "stage": item.get("stage"),
        "runner": (item.get("runner") or {}).get("description"),
        "allow_failure": item.get("allow_failure"),
    }
    return {k: v for k, v in result.items() if v is not None}


def collect_evidence(*, project: str, commit_sha: str, token: str, policy: dict,
                     api_get=gitlab_api_get, observed_at: str | None = None) -> dict:
    if not isinstance(project, str) or not project.strip():
        raise CollectionError("project must be a GitLab project ID or full path")
    if not SHA_RE.fullmatch(commit_sha):
        raise CollectionError("commit_sha must be a full 40- or 64-character hexadecimal SHA")
    if not token:
        raise CollectionError("GitLab token is required via GL_TOKEN or GITLAB_TOKEN")
    if not isinstance(policy, dict):
        raise CollectionError("policy must be a JSON object")
    required, max_age = policy.get("required_checks"), policy.get("max_age_seconds")
    if not isinstance(required, list) or not required or any(not isinstance(x, str) or not x for x in required):
        raise CollectionError("policy.required_checks must be a non-empty list of check names")
    if len(set(required)) != len(required):
        raise CollectionError("policy.required_checks must not contain duplicates")
    if not isinstance(max_age, int) or isinstance(max_age, bool) or max_age < 0:
        raise CollectionError("policy.max_age_seconds must be a non-negative integer")

    base = f"/projects/{quote(project, safe='')}"
    checks, sources, pipelines = [], [], []
    for path, source in (
        (f"{base}/repository/commits/{commit_sha}/statuses?all=true", "gitlab.commit_statuses"),
        (f"{base}/pipelines?sha={commit_sha}", "gitlab.pipelines"),
    ):
        try:
            records, pages = collect_pages(path, token, api_get=api_get)
            if source == "gitlab.commit_statuses":
                normalized = [_status(item, commit_sha) for item in records]
                if any(not isinstance(item.get("head_sha"), str) or item["head_sha"] != commit_sha for item in normalized):
                    raise CollectionError("GitLab status response contains a missing or different commit SHA")
                checks.extend(normalized)
            else:
                if any(item.get("sha") != commit_sha for item in records):
                    raise CollectionError("GitLab pipeline response contains a different commit SHA")
                pipelines = records
            sources.append({"source": source, "complete": True, "records_count": len(records), "pages": pages})
        except CollectionError as exc:
            sources.append({"source": source, "complete": False, "records_count": 0, "pages": 0, "error": str(exc)})

    for pipeline in pipelines:
        pipeline_id = pipeline.get("id")
        if not isinstance(pipeline_id, int):
            sources.append({"source": "gitlab.pipeline_jobs", "complete": False, "records_count": 0, "pages": 0,
                            "error": "pipeline record is missing a valid numeric ID"})
            continue
        try:
            jobs, pages = collect_pages(f"{base}/pipelines/{pipeline_id}/jobs?include_retried=true",
                                        token, api_get=api_get)
            normalized = [_job(job, commit_sha) for job in jobs]
            if any(not isinstance(item.get("head_sha"), str) or item["head_sha"] != commit_sha for item in normalized):
                raise CollectionError("GitLab pipeline job has a missing or different commit SHA")
            checks.extend(normalized)
            sources.append({"source": f"gitlab.pipeline_jobs:{pipeline_id}", "complete": True,
                            "records_count": len(jobs), "pages": pages})
        except CollectionError as exc:
            sources.append({"source": f"gitlab.pipeline_jobs:{pipeline_id}", "complete": False,
                            "records_count": 0, "pages": 0, "error": str(exc)})

    complete = bool(sources) and all(source["complete"] for source in sources)
    return {
        "schema_version": "1.0",
        "repository": {"provider": "gitlab", "full_name": project},
        "commit_sha": commit_sha,
        "observation": {"complete": complete,
                        "observed_at": observed_at or datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
                        "sources": sources},
        "policy": {"required_checks": required,
                   "allowed_neutral_checks": policy.get("allowed_neutral_checks", []),
                   "max_age_seconds": max_age},
        "checks": checks,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project", required=True, help="GitLab project ID or full path")
    parser.add_argument("--commit-sha", required=True, help="full commit SHA")
    parser.add_argument("--policy", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    token = os.environ.get("GL_TOKEN") or os.environ.get("GITLAB_TOKEN") or ""
    try:
        policy = json.loads(args.policy.read_text(encoding="utf-8"))
        evidence = collect_evidence(project=args.project, commit_sha=args.commit_sha,
                                    token=token, policy=policy)
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(evidence, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    except (OSError, json.JSONDecodeError, CollectionError) as exc:
        print(f"[fsa-commit-checks][blocked] {exc}", file=sys.stderr)
        return 2
    print(f"[fsa-commit-checks] evidence written to {args.output}; complete={evidence['observation']['complete']}")
    return 0 if evidence["observation"]["complete"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
