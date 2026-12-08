#!/usr/bin/env python3
"""Read-only, paginated GitHub/GitLab workflow evidence collectors.

This module emits a provider-neutral collection envelope. It does not assign
bottleneck scores, infer quota attribution, or perform provider mutations.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs, quote, urlencode, urlsplit, urlunsplit
from urllib.request import Request, urlopen

SCHEMA_VERSION = "1.0.0"
SECRET_KEY = re.compile(r"(token|secret|password|authorization|cookie|private.?key|credential)", re.I)
NEXT_LINK = re.compile(r'<([^>]+)>\s*;\s*rel="?next"?', re.I)


class CollectionError(RuntimeError):
    """A provider response or pagination contract could not be trusted."""


def _parse_time(value: str) -> datetime:
    try:
        result = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except (TypeError, ValueError):
        raise ValueError("timestamps must be ISO-8601") from None
    if result.tzinfo is None:
        raise ValueError("timestamps must include a timezone")
    return result.astimezone(timezone.utc)


def _redact(value: Any) -> Any:
    """Redact secret-like keys recursively before any evidence is retained."""
    if isinstance(value, dict):
        return {str(k): ("[REDACTED]" if SECRET_KEY.search(str(k)) else _redact(v))
                for k, v in value.items()}
    if isinstance(value, list):
        return [_redact(v) for v in value]
    return value


def _same_endpoint(candidate: str, current: str) -> bool:
    a, b = urlsplit(candidate), urlsplit(current)
    return (a.scheme == b.scheme and a.netloc.lower() == b.netloc.lower()
            and a.path == b.path and a.username is None and a.password is None
            and not a.fragment)


class HTTPJSONClient:
    """Minimal GET-only provider client; tokens are read from environment only."""

    def __init__(self, token: str | None = None, *, timeout: int = 20):
        self.token = token
        self.timeout = timeout

    def get(self, url: str) -> tuple[Any, dict[str, str]]:
        headers = {"Accept": "application/json", "User-Agent": "FSA-Bottleneck-Collector/1.0"}
        if self.token:
            headers["Authorization"] = "Bearer " + self.token
        request = Request(url, headers=headers, method="GET")
        try:
            with urlopen(request, timeout=self.timeout) as response:
                payload = json.loads(response.read().decode("utf-8"))
                return payload, {k.lower(): v for k, v in response.headers.items()}
        except HTTPError as exc:
            # Never include response bodies or request headers in diagnostics.
            raise CollectionError(f"provider returned HTTP {exc.code}") from None
        except (URLError, TimeoutError, OSError, UnicodeDecodeError, json.JSONDecodeError):
            raise CollectionError("provider request failed or returned invalid JSON") from None


def _next_url(current: str, headers: dict[str, str]) -> str | None:
    link = headers.get("link", "")
    match = NEXT_LINK.search(link)
    if match:
        candidate = match.group(1)
        if not _same_endpoint(candidate, current):
            raise CollectionError("pagination link changed origin or endpoint")
        return candidate
    next_page = headers.get("x-next-page", "").strip()
    if next_page:
        if not next_page.isdigit() or int(next_page) < 1:
            raise CollectionError("provider returned an invalid next-page cursor")
        parts = urlsplit(current)
        query = parse_qs(parts.query, keep_blank_values=True)
        query["page"] = [next_page]
        return urlunsplit((parts.scheme, parts.netloc, parts.path, urlencode(query, doseq=True), ""))
    return None


def paginate(
    client: Any,
    url: str,
    *,
    item_key: str | None = None,
    total_key: str | None = None,
    max_pages: int = 20,
    max_records: int = 2000,
) -> dict[str, Any]:
    """Collect sequential pages; any cap, malformed page, or failed page is incomplete."""
    records: list[dict[str, Any]] = []
    gaps: list[str] = []
    pages = 0
    expected_total: int | None = None
    current: str | None = url
    seen: set[str] = set()
    while current:
        if current in seen:
            gaps.append("pagination cursor repeated")
            break
        if pages >= max_pages:
            gaps.append("maximum page limit reached")
            break
        if len(records) >= max_records:
            gaps.append("maximum record limit reached")
            break
        seen.add(current)
        try:
            payload, headers = client.get(current)
        except CollectionError as exc:
            gaps.append(str(exc))
            break
        pages += 1
        if item_key:
            if not isinstance(payload, dict) or not isinstance(payload.get(item_key), list):
                gaps.append("provider page did not contain the expected record array")
                break
            page_records = payload[item_key]
            total = payload.get(total_key) if total_key else None
            if isinstance(total, int) and not isinstance(total, bool):
                expected_total = total
        else:
            page_records = payload
            if not isinstance(page_records, list):
                gaps.append("provider page was not an array")
                break
        if any(not isinstance(item, dict) for item in page_records):
            gaps.append("provider page contained a non-object record")
            break
        remaining = max_records - len(records)
        if len(page_records) > remaining:
            records.extend(page_records[:remaining])
            gaps.append("maximum record limit reached within provider page")
            break
        records.extend(page_records)
        try:
            current = _next_url(current, headers)
        except CollectionError as exc:
            gaps.append(str(exc))
            break
    if expected_total is not None and expected_total != len(records):
        gaps.append(f"provider total_count mismatch: expected {expected_total}, collected {len(records)}")
    return {
        "records": records,
        "pages": pages,
        "expected_total": expected_total,
        "collected": len(records),
        "complete": not gaps and current is None,
        "gaps": gaps,
    }


def _record(provider: str, scope: str, kind: str, item: dict[str, Any]) -> dict[str, Any]:
    """Project provider objects onto an allowlisted, secret-minimal evidence shape."""
    if provider == "github":
        record_id = item.get("id")
        name = item.get("name") or item.get("display_title") or item.get("run_number")
        status = item.get("status")
        conclusion = item.get("conclusion")
        created = item.get("created_at")
        started = item.get("run_started_at") or item.get("started_at")
        completed = item.get("updated_at") if status == "completed" else None
        url = item.get("html_url")
    else:
        record_id = item.get("id")
        name = item.get("name") or item.get("ref") or item.get("stage")
        status = item.get("status")
        conclusion = item.get("failure_reason")
        created = item.get("created_at")
        started = item.get("started_at")
        completed = item.get("finished_at")
        url = item.get("web_url")
    return {
        "provider": provider,
        "scope": scope,
        "kind": kind,
        "record_id": str(record_id) if record_id is not None else None,
        "name": str(name) if name is not None else None,
        "status": str(status) if status is not None else "unknown",
        "conclusion": str(conclusion) if conclusion is not None else None,
        "created_at": created,
        "started_at": started,
        "completed_at": completed,
        "source_reference": url if isinstance(url, str) else None,
    }


def collect_github(
    scope: str, start: str, end: str, *, client: Any | None = None,
    api_url: str = "https://api.github.com", max_pages: int = 20,
) -> dict[str, Any]:
    if not re.fullmatch(r"[^/\s]+/[^/\s]+", scope):
        raise ValueError("GitHub scope must be owner/repository")
    start_dt, end_dt = _parse_time(start), _parse_time(end)
    if start_dt > end_dt:
        raise ValueError("start must not be after end")
    client = client or HTTPJSONClient(os.getenv("GITHUB_TOKEN") or os.getenv("GH_TOKEN"))
    owner, repository = scope.split("/", 1)
    created = f">={start_dt.date().isoformat()} <={end_dt.date().isoformat()}"
    query = urlencode({"per_page": 100, "created": created})
    endpoint = f"{api_url.rstrip('/')}/repos/{quote(owner)}/{quote(repository)}/actions/runs?{query}"
    page = paginate(client, endpoint, item_key="workflow_runs", total_key="total_count", max_pages=max_pages)
    records = [_record("github", scope, "workflow_run", item) for item in page["records"]]
    return _envelope("github", scope, start, end, records, [{
        "endpoint": "actions/workflow-runs", **{k: page[k] for k in ("pages", "expected_total", "collected", "complete", "gaps")}
    }])


def collect_gitlab(
    scope: str, start: str, end: str, *, client: Any | None = None,
    api_url: str = "https://gitlab.com/api/v4", max_pages: int = 20,
) -> dict[str, Any]:
    start_dt, end_dt = _parse_time(start), _parse_time(end)
    if start_dt > end_dt:
        raise ValueError("start must not be after end")
    client = client or HTTPJSONClient(os.getenv("GITLAB_TOKEN"))
    project = quote(scope, safe="")
    query = urlencode({
        "per_page": 100,
        "updated_after": start_dt.isoformat().replace("+00:00", "Z"),
        "updated_before": end_dt.isoformat().replace("+00:00", "Z"),
        "order_by": "updated_at",
        "sort": "asc",
    })
    endpoint = f"{api_url.rstrip('/')}/projects/{project}/pipelines?{query}"
    pipelines = paginate(client, endpoint, max_pages=max_pages)
    records: list[dict[str, Any]] = []
    gaps = list(pipelines["gaps"])
    job_pages = 0
    for pipeline in pipelines["records"]:
        pipeline_id = pipeline.get("id")
        if not isinstance(pipeline_id, int) or isinstance(pipeline_id, bool):
            gaps.append("pipeline record lacked an integer ID; job collection skipped")
            continue
        records.append(_record("gitlab", scope, "pipeline", pipeline))
        jobs_url = f"{api_url.rstrip('/')}/projects/{project}/pipelines/{pipeline_id}/jobs?per_page=100"
        jobs = paginate(client, jobs_url, max_pages=max_pages)
        job_pages += jobs["pages"]
        gaps.extend(jobs["gaps"])
        records.extend(_record("gitlab", scope, "job", job) for job in jobs["records"])
    coverage = {
        "endpoint": "projects/pipelines+pipeline/jobs",
        "pages": pipelines["pages"] + job_pages,
        "expected_total": pipelines["expected_total"],
        "collected": pipelines["collected"],
        "complete": pipelines["complete"] and not gaps,
        "gaps": gaps,
    }
    return _envelope("gitlab", scope, start, end, records, [coverage])


def _envelope(provider: str, scope: str, start: str, end: str,
              records: list[dict[str, Any]], coverage: list[dict[str, Any]]) -> dict[str, Any]:
    complete = all(item["complete"] for item in coverage)
    return {
        "schema_version": SCHEMA_VERSION,
        "provider": provider,
        "scope": scope,
        "collected_at": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        "collection_window": {"start": start, "end": end},
        "status": "complete" if complete else "partial",
        "records": _redact(records),
        "coverage": coverage,
        "read_only": True,
        "mutations_performed": False,
        "limitations": [] if complete else ["One or more provider pages or child collections are incomplete."],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--provider", choices=("github", "gitlab"), required=True)
    parser.add_argument("--scope", required=True, help="GitHub owner/repository or GitLab project ID/path")
    parser.add_argument("--since", required=True, help="ISO-8601 inclusive lower bound")
    parser.add_argument("--until", required=True, help="ISO-8601 inclusive upper bound")
    parser.add_argument("--output", help="Output JSON path; defaults to stdout")
    args = parser.parse_args()
    try:
        report = (collect_github(args.scope, args.since, args.until) if args.provider == "github"
                  else collect_gitlab(args.scope, args.since, args.until))
        rendered = json.dumps(report, indent=2, sort_keys=True) + "\n"
        if args.output:
            Path(args.output).write_text(rendered, encoding="utf-8")
        else:
            sys.stdout.write(rendered)
    except (CollectionError, OSError, ValueError) as exc:
        print(f"bottleneck-collector: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
