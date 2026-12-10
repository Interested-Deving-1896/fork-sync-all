#!/usr/bin/env python3
"""Read-only KDE Invent to GitLab mirror ref-parity audit.

This tool never pushes, updates, or otherwise mutates either remote.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import quote
from urllib.request import Request, urlopen

GITLAB_API = "https://gitlab.com/api/v4"
NEON_GROUP_ID = "130739746"
KDE_GROUPS_ID = "130743027"
KDE_GROUPS_PREFIX = "openos-project/kde-ecosystem-deving/kde-groups/"
USER_AGENT = "fork-sync-all-kde-mirror-audit/1.0"


def request_json(url: str, attempts: int = 4) -> tuple[Any, dict[str, str]]:
    """Fetch JSON with bounded retries and return response headers."""
    for attempt in range(attempts):
        request = Request(url, headers={"User-Agent": USER_AGENT})
        try:
            with urlopen(request, timeout=30) as response:
                return json.load(response), dict(response.headers.items())
        except HTTPError as exc:
            if exc.code not in (429, 500, 502, 503, 504) or attempt == attempts - 1:
                raise
            retry_after = exc.headers.get("Retry-After", "")
            delay = int(retry_after) if retry_after.isdigit() else 2 ** attempt
            time.sleep(min(delay, 30))
        except (URLError, TimeoutError):
            if attempt == attempts - 1:
                raise
            time.sleep(2 ** attempt)
    raise RuntimeError("unreachable retry state")


def fetch_group_projects(group_id: str, include_subgroups: bool, include_archived: bool) -> list[dict[str, Any]]:
    projects: list[dict[str, Any]] = []
    page = 1
    while True:
        url = (
            f"{GITLAB_API}/groups/{quote(group_id, safe='')}/projects"
            f"?include_subgroups={'true' if include_subgroups else 'false'}"
            f"&per_page=100&page={page}"
        )
        if not include_archived:
            url += "&archived=false"
        batch, headers = request_json(url)
        if not isinstance(batch, list):
            raise ValueError(f"GitLab returned a non-list project page for group {group_id}")
        projects.extend(batch)
        next_page = headers.get("X-Next-Page") or headers.get("x-next-page")
        if not next_page:
            break
        page = int(next_page)
    return projects


def upstream_url(scope: str, project: dict[str, Any]) -> str:
    if scope == "neon":
        name = project.get("name")
        if not name or "/" in name:
            raise ValueError("Neon project has a missing or unsafe project name")
        return f"https://invent.kde.org/neon/{name}.git"
    full_path = project.get("path_with_namespace", "")
    if not full_path.startswith(KDE_GROUPS_PREFIX):
        raise ValueError(f"project path is outside expected KDE Groups prefix: {full_path!r}")
    relative_path = full_path[len(KDE_GROUPS_PREFIX):]
    if not relative_path or relative_path.startswith("/") or ".." in relative_path.split("/"):
        raise ValueError(f"invalid KDE Groups relative path: {relative_path!r}")
    return f"https://invent.kde.org/{relative_path}.git"


def remote_refs(url: str) -> dict[str, str]:
    result = subprocess.run(
        ["git", "ls-remote", "--heads", "--tags", url],
        check=True, capture_output=True, text=True, timeout=90,
    )
    refs: dict[str, str] = {}
    for line in result.stdout.splitlines():
        parts = line.split("\t", 1)
        if len(parts) != 2:
            continue
        sha, ref = parts
        if ref.endswith("^{}"):
            continue
        if ref.startswith("refs/heads/") or ref.startswith("refs/tags/"):
            refs[ref] = sha
    return refs


def compare_refs(upstream: dict[str, str], mirror: dict[str, str]) -> dict[str, Any]:
    differences = []
    for ref in sorted(set(upstream) | set(mirror)):
        source_sha = upstream.get(ref)
        mirror_sha = mirror.get(ref)
        if source_sha != mirror_sha:
            differences.append({
                "ref": ref,
                "upstream_sha": source_sha,
                "mirror_sha": mirror_sha,
                "difference": (
                    "missing_from_mirror" if mirror_sha is None
                    else "missing_from_upstream" if source_sha is None
                    else "sha_mismatch"
                ),
            })
    return {
        "status": "in_sync" if not differences else "drift",
        "upstream_ref_count": len(upstream),
        "mirror_ref_count": len(mirror),
        "differences": differences,
    }


def audit_project(scope: str, project: dict[str, Any]) -> dict[str, Any]:
    record: dict[str, Any] = {
        "scope": scope,
        "gitlab_project_id": project.get("id"),
        "gitlab_project_path": project.get("path_with_namespace"),
        "mirror_url": project.get("http_url_to_repo"),
    }
    try:
        source = upstream_url(scope, project)
        mirror = project.get("http_url_to_repo")
        if not mirror:
            raise ValueError("GitLab project has no HTTP clone URL")
        record["upstream_url"] = source
        record.update(compare_refs(remote_refs(source), remote_refs(mirror)))
    except Exception as exc:  # preserve per-project evidence and continue the audit
        record.update({"status": "error", "error": f"{type(exc).__name__}: {exc}"})
    return record


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scope", choices=("neon", "groups", "all"), default="all")
    parser.add_argument("--output", default="kde-mirror-parity.json")
    parser.add_argument("--fail-on-drift", action="store_true")
    args = parser.parse_args()

    scopes = ("neon", "groups") if args.scope == "all" else (args.scope,)
    report: dict[str, Any] = {
        "schema_version": 1,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "read_only": True,
        "scopes": {},
        "summary": {"projects": 0, "in_sync": 0, "drift": 0, "errors": 0},
    }
    for scope in scopes:
        group_id = NEON_GROUP_ID if scope == "neon" else KDE_GROUPS_ID
        projects = fetch_group_projects(
            group_id,
            include_subgroups=(scope == "groups"),
            include_archived=(scope == "neon"),
        )
        records = [audit_project(scope, project) for project in projects]
        report["scopes"][scope] = records
        for record in records:
            report["summary"]["projects"] += 1
            status = record["status"]
            if status in ("in_sync", "drift", "error"):
                report["summary"][status] += 1

    Path(args.output).write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps(report["summary"], sort_keys=True))
    if report["summary"]["errors"]:
        return 2
    if args.fail_on_drift and report["summary"]["drift"]:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
