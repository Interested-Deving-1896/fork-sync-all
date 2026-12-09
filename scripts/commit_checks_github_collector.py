#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Collect read-only GitHub commit-check evidence for one exact commit SHA.

The collector emits the UAAPI commit-check evidence envelope. It never writes
statuses, dispatches/reruns/cancels workflows, or changes repository settings.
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
from urllib.parse import parse_qs, urlparse
from urllib.request import Request, urlopen

API_ROOT = "https://api.github.com"
SHA_RE = re.compile(r"^(?:[0-9a-f]{40}|[0-9a-f]{64})$")
NEXT_RE = re.compile(r'<([^>]+)>\s*;\s*rel="next"')


class CollectionError(RuntimeError):
    """A provider response was unavailable or could not be proven complete."""


def github_api_get(url: str, token: str) -> tuple[dict | list, dict]:
    request = Request(
        url,
        headers={
            "Accept": "application/vnd.github+json",
            "Authorization": f"Bearer {token}",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "Fork-Sync-All-Commit-Checks-Collector",
        },
    )
    try:
        with urlopen(request, timeout=30) as response:
            payload = json.loads(response.read().decode("utf-8"))
            return payload, dict(response.headers.items())
    except HTTPError as exc:
        raise CollectionError(f"GitHub API returned HTTP {exc.code}") from exc
    except (URLError, TimeoutError, json.JSONDecodeError, UnicodeDecodeError) as exc:
        raise CollectionError(f"GitHub API request failed: {type(exc).__name__}") from exc


def _header(headers: dict, name: str) -> str:
    return next((str(value) for key, value in headers.items() if key.lower() == name.lower()), "")


def _next_url(headers: dict) -> str | None:
    match = NEXT_RE.search(_header(headers, "Link"))
    return match.group(1) if match else None


def collect_pages(path: str, token: str, *, api_get=github_api_get, max_pages: int = 100) -> tuple[list, int]:
    """Read every page, rejecting cross-origin or unexpected pagination links."""
    url = f"{API_ROOT}{path}?per_page=100&page=1"
    expected_path = urlparse(url).path
    records: list = []
    pages = 0
    expected_total = None
    while url:
        if pages >= max_pages:
            raise CollectionError("pagination page limit reached before completion")
        parsed = urlparse(url)
        if parsed.scheme != "https" or parsed.netloc != "api.github.com" or parsed.path != expected_path:
            raise CollectionError("provider returned an unsafe or unexpected pagination URL")
        query = parse_qs(parsed.query)
        if query.get("per_page") != ["100"] or query.get("page") != [str(pages + 1)]:
            raise CollectionError("provider returned non-sequential pagination")
        payload, headers = api_get(url, token)
        pages += 1
        if path.endswith("/check-runs"):
            if not isinstance(payload, dict) or not isinstance(payload.get("check_runs"), list):
                raise CollectionError("malformed Check Runs response")
            page_total = payload.get("total_count")
            if not isinstance(page_total, int) or page_total < 0:
                raise CollectionError("Check Runs response is missing a valid total_count")
            if expected_total is None:
                expected_total = page_total
            elif page_total != expected_total:
                raise CollectionError("Check Runs total_count changed during pagination")
            records.extend(payload["check_runs"])
        else:
            if not isinstance(payload, list):
                raise CollectionError("malformed Commit Statuses response")
            records.extend(payload)
        next_url = _next_url(headers)
        if next_url is None:
            url = ""
        else:
            url = next_url
    if expected_total is not None:
        if not isinstance(expected_total, int) or expected_total < 0 or len(records) < expected_total:
            raise CollectionError("Check Runs pagination ended before total_count was collected")
        if len(records) != expected_total:
            raise CollectionError("Check Runs pagination exceeded provider total_count")
    return records, pages


def _check_run(item: dict) -> dict:
    suite = item.get("check_suite") or {}
    normalized = {
        "name": item.get("name") or "(unnamed check run)",
        "head_sha": item.get("head_sha"),
        "status": item.get("status") or "unknown",
        "conclusion": item.get("conclusion"),
        "source": "github.check_run",
        "id": item.get("id"),
        "run_id": suite.get("id") or item.get("id"),
        "attempt": item.get("run_attempt") or 0,
        "started_at": item.get("started_at"),
        "completed_at": item.get("completed_at"),
        "updated_at": item.get("completed_at") or item.get("started_at") or item.get("created_at"),
        "target_url": item.get("html_url"),
        "app": (item.get("app") or {}).get("slug"),
        "check_suite_id": suite.get("id"),
    }
    return {key: value for key, value in normalized.items() if value is not None}


def _commit_status(item: dict) -> dict:
    normalized = {
        "name": item.get("context") or "(unnamed commit status)",
        "head_sha": item.get("sha"),
        "status": item.get("state") or "unknown",
        "conclusion": None,
        "source": "github.commit_status",
        "id": item.get("id"),
        "run_id": item.get("id"),
        "attempt": 0,
        "updated_at": item.get("updated_at") or item.get("created_at"),
        "target_url": item.get("target_url"),
        "description": item.get("description"),
    }
    return {key: value for key, value in normalized.items() if value is not None}


def collect_evidence(*, repository: str, commit_sha: str, token: str, policy: dict,
                     api_get=github_api_get, observed_at: str | None = None) -> dict:
    if not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", repository):
        raise CollectionError("repository must be owner/name")
    if not SHA_RE.fullmatch(commit_sha):
        raise CollectionError("commit_sha must be a full 40- or 64-character hexadecimal SHA")
    if not token:
        raise CollectionError("GitHub token is required via GH_TOKEN or GITHUB_TOKEN")
    if not isinstance(policy, dict):
        raise CollectionError("policy must be a JSON object")
    required = policy.get("required_checks")
    max_age = policy.get("max_age_seconds")
    if not isinstance(required, list) or not required or any(not isinstance(x, str) or not x for x in required):
        raise CollectionError("policy.required_checks must be a non-empty list of check names")
    if not isinstance(max_age, int) or isinstance(max_age, bool) or max_age < 0:
        raise CollectionError("policy.max_age_seconds must be a non-negative integer")

    base = f"/repos/{repository}/commits/{commit_sha}"
    checks: list[dict] = []
    sources = []
    for endpoint, source, transform in (
        (base + "/check-runs", "github.check_runs", _check_run),
        (base + "/statuses", "github.commit_statuses", _commit_status),
    ):
        try:
            records, pages = collect_pages(endpoint, token, api_get=api_get)
            if any(not isinstance(item, dict) for item in records):
                raise CollectionError("provider returned a malformed check/status record")
            normalized = [transform(item) for item in records]
            if any(not isinstance(item.get("head_sha"), str) or item.get("head_sha") != commit_sha for item in normalized):
                raise CollectionError("provider returned a check/status record with a missing or different commit SHA")
            checks.extend(normalized)
            sources.append({"source": source, "complete": True, "records_count": len(records), "pages": pages})
        except CollectionError as exc:
            sources.append({"source": source, "complete": False, "records_count": 0, "pages": 0, "error": str(exc)})

    complete = all(source["complete"] for source in sources)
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
    parser.add_argument("--policy", required=True, type=Path, help="JSON policy with required_checks and max_age_seconds")
    parser.add_argument("--output", required=True, type=Path, help="evidence JSON output path")
    args = parser.parse_args()
    token = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN") or ""
    try:
        policy = json.loads(args.policy.read_text(encoding="utf-8"))
        evidence = collect_evidence(repository=args.repository, commit_sha=args.commit_sha,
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
