#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Collect a bounded recent branch history with exact-SHA check evidence."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import sys
from urllib.parse import quote

from commit_checks_github_collector import API_ROOT, CollectionError, collect_evidence, github_api_get, _next_url

SHA_RE = re.compile(r"^(?:[0-9a-f]{40}|[0-9a-f]{64})$")


def collect_recent_branch_history(*, repository: str, branch: str, token: str,
                                  policy: dict, max_commits: int = 25,
                                  api_get=github_api_get,
                                  observed_at: str | None = None) -> dict:
    if not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", repository):
        raise CollectionError("repository must be owner/name")
    if not re.fullmatch(r"[A-Za-z0-9_./-]{1,200}", branch) or ".." in branch:
        raise CollectionError("branch must be a valid simple Git ref")
    if not isinstance(max_commits, int) or isinstance(max_commits, bool) or not 1 <= max_commits <= 100:
        raise CollectionError("max_commits must be between 1 and 100")
    if not token:
        raise CollectionError("GitHub token is required via GH_TOKEN or GITHUB_TOKEN")

    ref = quote(branch, safe="")
    url = f"{API_ROOT}/repos/{repository}/commits?sha={ref}&per_page={max_commits}&page=1"
    payload, headers = api_get(url, token)
    if not isinstance(payload, list) or len(payload) > max_commits:
        raise CollectionError("malformed branch commit-history response")
    if len(payload) < max_commits and _next_url(headers):
        raise CollectionError("branch commit-history page is incomplete")

    observed = observed_at or datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
    entries = []
    for item in payload:
        if not isinstance(item, dict) or not SHA_RE.fullmatch(str(item.get("sha", ""))):
            raise CollectionError("branch history contains a malformed or missing full commit SHA")
        sha = item["sha"]
        evidence = collect_evidence(
            repository=repository, commit_sha=sha, token=token, policy=policy,
            api_get=api_get, observed_at=observed,
        )
        commit_meta = item.get("commit") or {}
        committer = commit_meta.get("committer") or {}
        entries.append({
            "commit_sha": sha,
            "url": item.get("html_url"),
            "committed_at": committer.get("date"),
            "message_subject": str(commit_meta.get("message") or "").splitlines()[0][:200],
            "evidence": evidence,
        })

    complete = all(entry["evidence"]["observation"]["complete"] for entry in entries)
    return {
        "schema_version": "1.0",
        "repository": {"provider": "github", "full_name": repository},
        "ref": branch,
        "scope": {"kind": "latest_commits", "limit": max_commits, "returned": len(entries)},
        "observation": {
            "complete": complete,
            "observed_at": observed,
            "commit_history_page_complete": True,
            "commit_evidence_complete": complete,
        },
        "commits": entries,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repository", required=True, help="GitHub owner/name")
    parser.add_argument("--branch", default="main", help="branch/ref name (default: main)")
    parser.add_argument("--max-commits", type=int, default=25, help="recent commit window, 1-100 (default: 25)")
    parser.add_argument("--policy", required=True, type=Path, help="JSON policy with required_checks and max_age_seconds")
    parser.add_argument("--output", required=True, type=Path, help="history evidence JSON output path")
    args = parser.parse_args()
    token = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN") or ""
    try:
        policy = json.loads(args.policy.read_text(encoding="utf-8"))
        result = collect_recent_branch_history(
            repository=args.repository, branch=args.branch, token=token,
            policy=policy, max_commits=args.max_commits,
        )
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    except (OSError, json.JSONDecodeError, CollectionError) as exc:
        print(f"[fsa-commit-checks][blocked] {exc}", file=sys.stderr)
        return 2
    print(f"[fsa-commit-checks] collected {result['scope']['returned']} commits; complete={result['observation']['complete']}")
    return 0 if result["observation"]["complete"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
