#!/usr/bin/env python3
"""Read-only provider collector plus provider-neutral commit lifecycle aggregation."""
from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import datetime, timezone

from scripts.collect_github_commit_evidence import collect as collect_github
from scripts.collect_gitlab_commit_evidence import collect as collect_gitlab
from scripts.commit_lifecycle_engine import aggregate


def observe(provider: str, repository: str, commit_sha: str, token: str | None = None,
            api_root: str = "https://gitlab.com/api/v4",
            github_api_root: str = "https://api.github.com") -> dict:
    try:
        if provider == "github":
            observation = collect_github(repository, commit_sha, token=token, api_root=github_api_root)
        elif provider == "gitlab":
            observation = collect_gitlab(repository, commit_sha, token=token, api_root=api_root)
        else:
            raise ValueError("provider must be github or gitlab")
    except (ValueError, RuntimeError) as exc:
        observation = {
            "schema_version": "1.0", "provider": provider, "repository": repository,
            "commit_sha": commit_sha,
            "observed_at": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
            "collection_complete": False, "check_runs": [], "commit_statuses": [],
            "errors": [str(exc)],
        }
    result = aggregate(observation)
    if result.get("commit_sha", "").lower() != commit_sha.lower():
        result["classification"] = "incomplete"
        result["is_verified_success"] = False
        result["collection_complete"] = False
        result["errors"].append("collected commit SHA does not match requested SHA")
    return {"observation": observation, "result": result}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--provider", choices=("github", "gitlab"), required=True)
    parser.add_argument("--repository", required=True,
                        help="GitHub owner/name or GitLab namespace/project path")
    parser.add_argument("--commit-sha", required=True, help="full 40-character SHA")
    parser.add_argument("--api-root", default=os.environ.get(
        "GITLAB_API_ROOT", "https://gitlab.com/api/v4"),
        help="GitLab API root; used only with --provider gitlab")
    parser.add_argument("--github-api-root", default=os.environ.get(
        "GITHUB_API_ROOT", "https://api.github.com"),
        help="GitHub API root; supports GitHub Enterprise /api/v3")
    args = parser.parse_args(argv)
    token = ((os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN"))
             if args.provider == "github" else
             (os.environ.get("GITLAB_TOKEN") or os.environ.get("GITLAB_ACCESS_TOKEN")))
    payload = observe(args.provider, args.repository, args.commit_sha, token, args.api_root, args.github_api_root)
    sys.stdout.write(json.dumps(payload, indent=2, sort_keys=True) + "\n")
    return 0 if payload["result"]["is_verified_success"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
