#!/usr/bin/env python3
"""Build a sanitized, read-only dashboard snapshot from GitHub Actions."""
from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "config/kcm-dashboard-engine.json"
API = "https://api.github.com"


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def normalize_run(run: dict, now: datetime | None = None) -> dict:
    now = now or utc_now()
    status = run.get("status")
    conclusion = run.get("conclusion")
    if status == "completed":
        state = "healthy" if conclusion == "success" else (
            "failed" if conclusion == "failure" else "degraded"
        )
    elif status == "in_progress":
        state = "running"
    elif status in ("queued", "waiting", "pending", "requested"):
        state = "queued"
    else:
        state = "unknown"

    updated = run.get("updated_at")
    stale = True
    if updated:
        try:
            observed = datetime.fromisoformat(updated.replace("Z", "+00:00"))
            stale = (now - observed).total_seconds() > 7200
        except (TypeError, ValueError):
            stale = True
    if stale:
        state = "unknown"

    return {
        "id": run.get("id"),
        "name": run.get("name"),
        "state": state,
        "provider_status": status or "unknown",
        "provider_conclusion": conclusion,
        "url": run.get("html_url"),
        "head_sha": run.get("head_sha"),
        "branch": run.get("head_branch"),
        "event": run.get("event"),
        "created_at": run.get("created_at"),
        "updated_at": updated,
        "stale": stale,
    }


def api_get(url: str, token: str) -> dict:
    request = urllib.request.Request(
        url,
        headers={
            "Accept": "application/vnd.github+json",
            "Authorization": f"Bearer {token}",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "fsa-agnostic-kcm-dashboard",
        },
    )
    with urllib.request.urlopen(request, timeout=20) as response:
        return json.loads(response.read().decode("utf-8"))


def build_snapshot(repository: str, token: str, now: datetime | None = None) -> dict:
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    now = now or utc_now()
    sources = []
    for item in manifest["workflows"]:
        filename = Path(item["file"]).name
        url = f"{API}/repos/{repository}/actions/workflows/{filename}/runs?per_page=1"
        try:
            payload = api_get(url, token)
            runs = payload.get("workflow_runs", [])
            latest = normalize_run(runs[0], now) if runs else None
            sources.append({
                "id": item["id"],
                "role": item["role"],
                "source_workflow": item["file"],
                "state": latest["state"] if latest else "unknown",
                "latest_run": latest,
                "error": None,
            })
        except (urllib.error.URLError, urllib.error.HTTPError, TimeoutError, ValueError) as exc:
            sources.append({
                "id": item["id"],
                "role": item["role"],
                "source_workflow": item["file"],
                "state": "unknown",
                "latest_run": None,
                "error": type(exc).__name__,
            })

    try:
        core = api_get(f"{API}/rate_limit", token).get("resources", {}).get("core", {})
        quota = {
            "remaining": core.get("remaining"),
            "limit": core.get("limit"),
            "reset_at": datetime.fromtimestamp(core["reset"], timezone.utc).isoformat()
            if isinstance(core.get("reset"), (int, float)) else None,
            "state": "healthy" if isinstance(core.get("remaining"), int) and core["remaining"] > 0 else "unknown",
        }
    except (urllib.error.URLError, urllib.error.HTTPError, TimeoutError, ValueError) as exc:
        quota = {"state": "unknown", "error": type(exc).__name__}

    return {
        "schema_version": 1,
        "engine": manifest["engine"]["id"],
        "mode": "read-only",
        "repository": repository,
        "observed_at": now.isoformat(),
        "sources": sources,
        "quota": quota,
        "capabilities": {"observe": True, "configure": False, "dispatch": False},
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repository", default=os.environ.get("GITHUB_REPOSITORY", ""))
    parser.add_argument("--output", help="Write JSON to this path instead of stdout")
    args = parser.parse_args()
    token = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN")
    if not args.repository or "/" not in args.repository:
        parser.error("--repository or GITHUB_REPOSITORY must be owner/repo")
    if not token:
        parser.error("GH_TOKEN or GITHUB_TOKEN is required for read-only GitHub API access")
    rendered = json.dumps(build_snapshot(args.repository, token), indent=2, sort_keys=True) + "\n"
    if args.output:
        Path(args.output).write_text(rendered, encoding="utf-8")
    else:
        sys.stdout.write(rendered)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
