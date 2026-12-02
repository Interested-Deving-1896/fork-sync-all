#!/usr/bin/env python3
"""Bounded, read-only GitHub Actions and GitLab CI evidence collectors.

Credentials are read only from the process environment. No redirects, retries,
writes, dispatches, issue mutations, or log downloads are performed.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from typing import Any

from ci_failure_adapters import adapt_github_run, adapt_gitlab_pipeline
from ci_failure_audit import audit, redact

DEFAULT_TIMEOUT = 15
MAX_RESPONSE_BYTES = 2 * 1024 * 1024
MAX_TOTAL_RESPONSE_BYTES = 10 * 1024 * 1024
MAX_PAGES = 3
MAX_RUNS = 30
MAX_ATTEMPTS = 5
MAX_REQUESTS = 100


class CollectionError(RuntimeError):
    """A provider request failed or returned an unsafe/incomplete response."""


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


class ReadOnlyClient:
    def __init__(self, provider: str, token: str, *, timeout: int = DEFAULT_TIMEOUT,
                 max_requests: int = MAX_REQUESTS, max_total_bytes: int = MAX_TOTAL_RESPONSE_BYTES, opener=None):
        if not token or "\r" in token or "\n" in token:
            raise ValueError("provider token is missing or contains invalid header characters")
        self.provider = provider
        self.token = token
        self.timeout = timeout
        self.max_requests = max_requests
        self.max_total_bytes = max_total_bytes
        self.bytes_read = 0
        self.requests = 0
        self.opener = opener or urllib.request.build_opener(NoRedirect())

    def get_json(self, url: str) -> tuple[Any, dict[str, str]]:
        parsed = urllib.parse.urlparse(url)
        expected = "api.github.com" if self.provider == "github" else "gitlab.com"
        if parsed.scheme != "https" or parsed.hostname != expected or parsed.username or parsed.password:
            raise CollectionError("request URL is outside the configured provider API")
        if self.requests >= self.max_requests:
            raise CollectionError("request budget exhausted")
        self.requests += 1
        headers = {"Accept": "application/vnd.github+json" if self.provider == "github" else "application/json",
                   "User-Agent": "FSA-CI-Failure-Audit/1.0"}
        headers["Authorization"] = ("Bearer " if self.provider == "github" else "Bearer ") + self.token
        if self.provider == "gitlab":
            headers["PRIVATE-TOKEN"] = self.token
            headers.pop("Authorization", None)
        request = urllib.request.Request(url, headers=headers, method="GET")
        try:
            with self.opener.open(request, timeout=self.timeout) as response:
                status = getattr(response, "status", 200)
                if status != 200:
                    raise CollectionError(f"provider returned HTTP {status}")
                remaining = self.max_total_bytes - self.bytes_read
                if remaining <= 0:
                    raise CollectionError("total response-byte budget exhausted")
                raw = response.read(min(MAX_RESPONSE_BYTES, remaining) + 1)
                response_headers = {k.lower(): v for k, v in response.headers.items()}
        except urllib.error.HTTPError as exc:
            raise CollectionError(f"provider returned HTTP {exc.code}") from None
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            raise CollectionError(f"provider transport failed: {type(exc).__name__}") from None
        if len(raw) > MAX_RESPONSE_BYTES:
            raise CollectionError("provider response exceeded byte limit")
        if self.bytes_read + len(raw) > self.max_total_bytes:
            raise CollectionError("total response-byte budget exceeded")
        self.bytes_read += len(raw)
        try:
            return json.loads(raw.decode("utf-8")), response_headers
        except (UnicodeDecodeError, json.JSONDecodeError):
            raise CollectionError("provider response was not valid UTF-8 JSON") from None


def _github_next(headers: dict[str, str]) -> bool:
    link = headers.get("link", "")
    return bool(re.search(r'<[^>]+>;\s*rel="next"', link))


def _gitlab_next(headers: dict[str, str]) -> bool:
    return bool(headers.get("x-next-page", "").strip())


def collect_github(repository: str, client: ReadOnlyClient, *, max_pages: int = MAX_PAGES,
                   max_runs: int = MAX_RUNS) -> dict[str, Any]:
    if not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", repository):
        raise ValueError("GitHub project must be owner/repository")
    base = "https://api.github.com/repos/" + repository
    records: list[dict[str, Any]] = []
    state = "available"
    runs: list[dict[str, Any]] = []
    next_page = True
    try:
        for page in range(1, max_pages + 1):
            data, headers = client.get_json(f"{base}/actions/runs?per_page=100&page={page}")
            batch = data.get("workflow_runs") if isinstance(data, dict) else None
            if not isinstance(batch, list):
                raise CollectionError("GitHub workflow-runs response lacked workflow_runs")
            runs.extend(batch)
            next_page = _github_next(headers)
            if not next_page:
                break
        if next_page or len(runs) > max_runs:
            state = "partial"
        runs = runs[:max_runs]
    except CollectionError:
        return {"provider":"github","project":repository,"transport_status":"unavailable",
                "evidence_complete":False,"error":"workflow-run discovery failed","records":
                [{"provider":"github","project":repository,"transport_status":"unavailable",
                  "evidence_complete":False,"failure_message":"workflow-run discovery failed"}]}

    for run in runs:
        run_id = run.get("id")
        try:
            total_attempts = max(1, int(run.get("run_attempt") or 1))
        except (TypeError, ValueError):
            total_attempts = 1
            state = "partial"
        first_attempt = max(1, total_attempts - MAX_ATTEMPTS + 1)
        if first_attempt > 1:
            state = "partial"
        for attempt in range(first_attempt, total_attempts + 1):
            jobs: list[dict[str, Any]] = []
            jobs_complete = True
            next_jobs = True
            try:
                if not isinstance(run_id, int):
                    raise CollectionError("workflow run lacked numeric id")
                for page in range(1, max_pages + 1):
                    data, headers = client.get_json(
                        f"{base}/actions/runs/{run_id}/attempts/{attempt}/jobs?per_page=100&page={page}")
                    batch = data.get("jobs") if isinstance(data, dict) else None
                    if not isinstance(batch, list):
                        raise CollectionError("GitHub jobs response lacked jobs")
                    jobs.extend(batch)
                    next_jobs = _github_next(headers)
                    if not next_jobs:
                        break
                if next_jobs:
                    jobs_complete = False
            except CollectionError:
                jobs_complete = False
            if not jobs_complete or not jobs:
                state = "partial"
            row_state = "partial" if state == "partial" else "available"
            attempt_run = dict(run)
            attempt_run["run_attempt"] = attempt
            mapped = adapt_github_run(attempt_run, jobs, project=repository, transport_status=row_state)
            # Logs are intentionally not downloaded in this first collector.
            # Their absence is explicit, so evidence_complete remains false.
            for row in mapped:
                row["evidence_complete"] = False
                row["logs_excerpt"] = ""
            records.extend(mapped)
    if not records:
        records.append({"provider":"github","project":repository,"status":"unknown",
                        "transport_status":"partial","evidence_complete":False,
                        "failure_message":"no workflow runs were returned; absence is not proof of health"})
        state = "partial"
    records = [redact(record) for record in records]
    return {"provider":"github","project":repository,"transport_status":state,
            "evidence_complete":False,"requests_used":client.requests,"records":records}


def _gitlab_failures(report: Any) -> list[dict[str, str]]:
    failures = []
    suites = report.get("test_suites", []) if isinstance(report, dict) else []
    if not isinstance(suites, list):
        return failures
    for suite in suites[:200]:
        if not isinstance(suite, dict):
            continue
        cases = suite.get("test_cases", [])
        if not isinstance(cases, list):
            continue
        for case in cases[:1000]:
            if isinstance(case, dict) and str(case.get("status", "")).lower() in {"failed", "error"}:
                failures.append({"suite":str(suite.get("name") or "unknown"),
                                 "name":str(case.get("name") or "unknown"),
                                 "message":str(case.get("failure_message") or case.get("system_output") or "")[:4000]})
    return failures


def collect_gitlab(project: str, client: ReadOnlyClient, *, max_pages: int = MAX_PAGES,
                   max_runs: int = MAX_RUNS) -> dict[str, Any]:
    if not project.strip():
        raise ValueError("GitLab project path is required")
    encoded = urllib.parse.quote(project, safe="")
    base = f"https://gitlab.com/api/v4/projects/{encoded}"
    pipelines: list[dict[str, Any]] = []
    state = "available"
    next_page = True
    try:
        for page in range(1, max_pages + 1):
            data, headers = client.get_json(
                f"{base}/pipelines?per_page=100&page={page}&order_by=id&sort=desc")
            if not isinstance(data, list):
                raise CollectionError("GitLab pipelines response was not an array")
            pipelines.extend(data)
            next_page = _gitlab_next(headers)
            if not next_page:
                break
        if next_page or len(pipelines) > max_runs:
            state = "partial"
        pipelines = pipelines[:max_runs]
    except CollectionError:
        return {"provider":"gitlab","project":project,"transport_status":"unavailable",
                "evidence_complete":False,"error":"pipeline discovery failed","records":
                [{"provider":"gitlab","project":project,"transport_status":"unavailable",
                  "evidence_complete":False,"failure_message":"pipeline discovery failed"}]}

    records: list[dict[str, Any]] = []
    for pipeline in pipelines:
        pipeline_id = pipeline.get("id")
        jobs: list[dict[str, Any]] = []
        jobs_complete = True
        report_complete = True
        try:
            if not isinstance(pipeline_id, int):
                raise CollectionError("pipeline lacked numeric id")
            for page in range(1, max_pages + 1):
                data, headers = client.get_json(
                    f"{base}/pipelines/{pipeline_id}/jobs?include_retried=true&per_page=100&page={page}")
                if not isinstance(data, list):
                    raise CollectionError("GitLab jobs response was not an array")
                jobs.extend(data)
                more = _gitlab_next(headers)
                if not more:
                    break
                if page == max_pages:
                    jobs_complete = False
            report, _ = client.get_json(f"{base}/pipelines/{pipeline_id}/test_report")
            failures = _gitlab_failures(report)
        except CollectionError:
            jobs_complete = False
            failures = []
            report_complete = False
        if not jobs_complete or not jobs or not report_complete:
            state = "partial"
        row_state = "available" if state == "available" else "partial"
        mapped = adapt_gitlab_pipeline(pipeline, jobs, project=project, transport_status=row_state)
        for row in mapped:
            row["evidence_complete"] = False
        for failure in failures:
            records.append({"provider":"gitlab","project":project,"pipeline_id":pipeline_id,
                "commit_sha":pipeline.get("sha",""),"ref":pipeline.get("ref",""),
                "status":"failed","conclusion":"failed","job_name":"test-report:"+failure["suite"],
                "step_name":failure["name"],"failure_message":failure["message"],
                "transport_status":row_state,"evidence_complete":True,
                "source_url":pipeline.get("web_url",""),"observed_at":pipeline.get("updated_at","")})
        records.extend(mapped)
    if not records:
        records.append({"provider":"gitlab","project":project,"status":"unknown",
                        "transport_status":"partial","evidence_complete":False,
                        "failure_message":"no pipelines were returned; absence is not proof of health"})
        state = "partial"
    records = [redact(record) for record in records]
    return {"provider":"gitlab","project":project,"transport_status":state,
            "evidence_complete":False,"requests_used":client.requests,"records":records}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--provider", choices=("github","gitlab"), required=True)
    parser.add_argument("--project", required=True, help="GitHub owner/repo or GitLab group/project")
    parser.add_argument("--output")
    args = parser.parse_args()
    env_name = "GITHUB_TOKEN" if args.provider == "github" else "GITLAB_TOKEN"
    token = os.environ.get(env_name, "")
    if not token:
        print(f"ci-failure-collect: missing {env_name}; no request made", file=sys.stderr)
        return 2
    try:
        # Validate the credential before any network operation, but keep malformed
        # header input on the same clean CLI error path as other configuration errors.
        client = ReadOnlyClient(args.provider, token)
        result = (collect_github(args.project, client) if args.provider == "github"
                  else collect_gitlab(args.project, client))
        report = audit({"records":result["records"]})
        rendered = json.dumps({"collection":{k:v for k,v in result.items() if k != "records"},
                               "audit":report}, indent=2, sort_keys=True) + "\n"
        if args.output:
            with open(args.output, "w", encoding="utf-8") as stream:
                stream.write(rendered)
        else:
            sys.stdout.write(rendered)
    except (ValueError, OSError) as exc:
        print(f"ci-failure-collect: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
