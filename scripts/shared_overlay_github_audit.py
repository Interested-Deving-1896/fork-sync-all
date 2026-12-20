#!/usr/bin/env python3
"""Read-only GitHub PR/check auditor that emits a machine-readable audit record.

This tool never writes to GitHub. It binds every check observation to the PR's
current immutable head SHA and fails closed when check data is missing/pending.
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import os
import sys
import urllib.error
import urllib.request
from typing import Any

API = "https://api.github.com"


class AuditError(ValueError):
    pass


class GitHubReadOnly:
    def __init__(self, token: str):
        self.token = token

    def get(self, path: str) -> Any:
        request = urllib.request.Request(
            API + path,
            headers={
                "Authorization": "Bearer " + self.token,
                "Accept": "application/vnd.github+json",
                "X-GitHub-Api-Version": "2022-11-28",
                "User-Agent": "FSA-Shared-Overlay-Auditor",
            },
        )
        try:
            with urllib.request.urlopen(request, timeout=30) as response:
                raw = response.read()
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", "replace")
            raise AuditError(f"GitHub API GET {path} returned HTTP {exc.code}: {detail[:1000]}") from exc
        except (urllib.error.URLError, TimeoutError) as exc:
            raise AuditError(f"GitHub API transport failure: {exc}") from exc
        return json.loads(raw) if raw else {}


def build_audit(repository: str, pr_number: int, pr: dict[str, Any],
                check_runs: dict[str, Any], combined_status: dict[str, Any],
                observed_at: str) -> dict[str, Any]:
    if not isinstance(pr, dict) or not isinstance(check_runs, dict) or not isinstance(combined_status, dict):
        raise AuditError("PR, check-runs, and combined-status responses must be objects")
    head = pr.get("head")
    if not isinstance(head, dict) or not isinstance(head.get("sha"), str) or len(head["sha"]) != 40:
        raise AuditError("PR response lacks a full immutable head SHA")
    sha = head["sha"]
    runs = check_runs.get("check_runs")
    statuses = combined_status.get("statuses", [])
    if not isinstance(runs, list) or not isinstance(statuses, list):
        raise AuditError("check-runs and statuses must be arrays")
    normalized = []
    for item in runs:
        if not isinstance(item, dict) or not isinstance(item.get("name"), str):
            raise AuditError("malformed check-run entry")
        normalized.append({
            "name": item["name"],
            "status": item.get("status", "unknown"),
            "conclusion": item.get("conclusion"),
            "details_url": item.get("html_url"),
            "head_sha": item.get("head_sha"),
        })
    normalized.sort(key=lambda x: (x["name"], x["details_url"] or ""))
    status_items = []
    for item in statuses:
        if not isinstance(item, dict):
            raise AuditError("malformed commit status entry")
        status_items.append({
            "context": item.get("context", "unknown"),
            "state": item.get("state", "unknown"),
            "target_url": item.get("target_url"),
        })
    status_items.sort(key=lambda x: (x["context"], x["target_url"] or ""))

    # A check run without an explicit matching SHA is not trustworthy evidence.
    # The endpoint is SHA-scoped, but the returned object must independently
    # confirm that binding; missing metadata must never be treated as a match.
    unbound_or_stale = [x for x in normalized if x["head_sha"] != sha]
    pending = [x for x in normalized if x["status"] != "completed"]
    failed = [x for x in normalized if x["status"] == "completed" and x["conclusion"] not in ("success", "neutral", "skipped")]
    status_pending = [x for x in status_items if x["state"] == "pending"]
    status_failed = [x for x in status_items if x["state"] not in ("success", "pending")]
    if pr.get("state") != "open":
        outcome = "blocked_pr_not_open"
    elif unbound_or_stale:
        outcome = "blocked_stale_check_evidence"
    elif pending or status_pending:
        outcome = "pending"
    elif failed or status_failed:
        outcome = "failed"
    elif not normalized and not status_items:
        outcome = "blocked_no_check_evidence"
    elif any(x["conclusion"] in ("skipped", "neutral") for x in normalized):
        outcome = "complete_with_skips_review_required"
    else:
        outcome = "success_review_required"
    record = {
        "schema_version": 1,
        "repository": repository,
        "pull_request_number": pr_number,
        "pull_request_state": pr.get("state"),
        "draft": pr.get("draft"),
        "head_sha": sha,
        "base_ref": (pr.get("base") or {}).get("ref"),
        "base_sha": (pr.get("base") or {}).get("sha"),
        "observed_at": observed_at,
        "outcome": outcome,
        "checks": normalized,
        "statuses": status_items,
        "merge_performed": False,
        "auto_merge_enabled": False,
    }
    canonical = json.dumps(record, sort_keys=True, separators=(",", ":")).encode("utf-8")
    record["record_sha256"] = hashlib.sha256(canonical).hexdigest()
    return record


def audit(repository: str, pr_number: int, api: Any,
          observed_at: str | None = None) -> dict[str, Any]:
    if "/" not in repository or pr_number < 1:
        raise AuditError("repository must be owner/name and PR number must be positive")
    owner, name = repository.split("/", 1)
    prefix = f"/repos/{owner}/{name}"
    pr = api.get(f"{prefix}/pulls/{pr_number}")
    head = (pr.get("head") or {}).get("sha")
    if not isinstance(head, str) or len(head) != 40:
        raise AuditError("PR response lacks a full immutable head SHA")
    checks = api.get(f"{prefix}/commits/{head}/check-runs")
    statuses = api.get(f"{prefix}/commits/{head}/status")
    return build_audit(repository, pr_number, pr, checks, statuses,
                       observed_at or dt.datetime.now(dt.timezone.utc).isoformat())


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", required=True, help="owner/name")
    parser.add_argument("--pr", required=True, type=int)
    parser.add_argument("--output", help="optional path for the JSON audit record")
    args = parser.parse_args()
    token = os.environ.get("GH_TOKEN")
    if not token:
        print(json.dumps({"outcome": "blocked", "error": "GH_TOKEN is required for read-only API access"}))
        return 2
    try:
        record = audit(args.repo, args.pr, GitHubReadOnly(token))
        rendered = json.dumps(record, indent=2, sort_keys=True) + "\n"
        if args.output:
            with open(args.output, "w", encoding="utf-8") as stream:
                stream.write(rendered)
        print(rendered, end="")
    except (OSError, AuditError, json.JSONDecodeError) as exc:
        print(json.dumps({"outcome": "blocked", "error": str(exc)}, indent=2))
        return 2
    return 0 if record["outcome"] in ("success_review_required", "complete_with_skips_review_required") else 1


if __name__ == "__main__":
    sys.exit(main())
