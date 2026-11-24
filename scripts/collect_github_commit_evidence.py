#!/usr/bin/env python3
"""Read-only GitHub commit evidence collector with fail-closed pagination."""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from datetime import datetime, timezone
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qsl, urlparse
from urllib.request import Request, urlopen

API_ROOT = "https://api.github.com"
API_VERSION = "2022-11-28"
MAX_PAGES = 1000


class CollectionError(RuntimeError):
    pass


def _validate_next_url(url: str, repository: str, commit_sha: str, api_root: str) -> None:
    parsed = urlparse(url)
    root = urlparse(api_root)
    if (parsed.scheme != "https" or parsed.hostname != root.hostname
            or parsed.port != root.port or parsed.username or parsed.password or parsed.fragment):
        raise CollectionError("pagination link points outside the trusted GitHub API origin")
    prefix = root.path.rstrip("/")
    expected_paths = {
        f"{prefix}/repos/{repository}/commits/{commit_sha}/check-runs",
        f"{prefix}/repos/{repository}/commits/{commit_sha}/statuses",
    }
    if parsed.path not in expected_paths:
        raise CollectionError("pagination link escapes the requested commit evidence endpoints")
    if any(key not in {"per_page", "page"} for key, _ in parse_qsl(parsed.query, keep_blank_values=True)):
        raise CollectionError("pagination link contains unexpected query parameters")


def _next_link(header: str | None) -> str | None:
    if not header:
        return None
    for part in header.split(","):
        match = re.match(r'\s*<([^>]+)>\s*;\s*rel="([^"]+)"', part)
        if match and match.group(2) == "next":
            return match.group(1)
    return None


def _get_json(url: str, token: str | None, opener=urlopen):
    headers = {
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": API_VERSION,
        "User-Agent": "Fork-Sync-All-Commit-Lifecycle-Engine",
    }
    if token:
        headers["Authorization"] = f"Bearer {token}"
    request = Request(url, headers=headers, method="GET")
    try:
        with opener(request, timeout=30) as response:
            raw = response.read()
            link = response.headers.get("Link")
    except HTTPError as exc:
        raise CollectionError(f"GitHub API returned HTTP {exc.code}") from exc
    except (URLError, TimeoutError, OSError) as exc:
        raise CollectionError(f"GitHub API request failed: {exc}") from exc
    try:
        payload = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise CollectionError("GitHub API returned malformed JSON") from exc
    return payload, link


def _collect_pages(url: str, repository: str, commit_sha: str, token: str | None, api_root: str, opener=urlopen):
    records, visited = [], set()
    page_count = 0
    while url:
        _validate_next_url(url, repository, commit_sha, api_root)
        if url in visited:
            raise CollectionError("pagination loop detected")
        visited.add(url)
        page_count += 1
        if page_count > MAX_PAGES:
            raise CollectionError("pagination exceeded safety limit")
        payload, link = _get_json(url, token, opener)
        if isinstance(payload, dict) and isinstance(payload.get("check_runs"), list):
            records.extend(payload["check_runs"])
        elif isinstance(payload, list):
            records.extend(payload)
        else:
            raise CollectionError("GitHub API response has an unexpected shape")
        url = _next_link(link)
    return records


def collect(repository: str, commit_sha: str, token: str | None = None, opener=urlopen, api_root: str = API_ROOT) -> dict:
    if not re.fullmatch(r"[^/]+/[^/]+", repository):
        raise ValueError("repository must be in owner/name form")
    if not re.fullmatch(r"[0-9a-fA-F]{40}", commit_sha):
        raise ValueError("commit_sha must be a full 40-character hexadecimal SHA")

    parsed_root = urlparse(api_root.rstrip("/"))
    if (parsed_root.scheme != "https" or not parsed_root.hostname or parsed_root.username
            or parsed_root.password or parsed_root.query or parsed_root.fragment):
        raise ValueError("api_root must be an HTTPS GitHub API root without credentials, query, or fragment")
    api_root = api_root.rstrip("/")
    base = f"{api_root}/repos/{repository}/commits/{commit_sha}"
    errors: list[str] = []
    checks: list[dict] = []
    statuses: list[dict] = []
    try:
        check_payload, check_link = _get_json(f"{base}/check-runs?per_page=100", token, opener)
        if not isinstance(check_payload, dict) or not isinstance(check_payload.get("check_runs"), list):
            raise CollectionError("check-runs response has an unexpected shape")
        checks.extend(check_payload["check_runs"])
        next_url = _next_link(check_link)
        if next_url:
            checks.extend(_collect_pages(next_url, repository, commit_sha, token, api_root, opener))
        total = check_payload.get("total_count")
        if not isinstance(total, int) or total < len(checks):
            raise CollectionError("check-runs total_count is missing or inconsistent")
        if total != len(checks):
            raise CollectionError("check-runs pagination did not collect total_count records")
    except CollectionError as exc:
        errors.append(f"check-runs: {exc}")

    try:
        statuses = _collect_pages(f"{base}/statuses?per_page=100", repository, commit_sha, token, api_root, opener)
    except CollectionError as exc:
        errors.append(f"commit-statuses: {exc}")

    # The status endpoint is newest-first, but select by timestamp rather than
    # trusting response order. Ambiguous/malformed contexts fail closed.
    latest: dict[str, dict] = {}
    for item in statuses:
        if not isinstance(item, dict) or not isinstance(item.get("context"), str) or not item["context"].strip():
            errors.append("commit-statuses: malformed context record")
            continue
        context = item["context"]
        timestamp = item.get("updated_at")
        if not isinstance(timestamp, str):
            errors.append(f"commit-statuses: missing updated_at for context {context}")
            continue
        try:
            parsed = datetime.fromisoformat(timestamp.replace("Z", "+00:00"))
        except ValueError:
            errors.append(f"commit-statuses: invalid updated_at for context {context}")
            continue
        previous = latest.get(context)
        if previous is None:
            latest[context] = item
        else:
            try:
                previous_time = datetime.fromisoformat(previous["updated_at"].replace("Z", "+00:00"))
            except (KeyError, ValueError):
                errors.append(f"commit-statuses: ambiguous timestamp for context {context}")
                continue
            if parsed > previous_time:
                latest[context] = item
            elif parsed == previous_time and item.get("state") != previous.get("state"):
                errors.append(f"commit-statuses: conflicting states at same timestamp for context {context}")

    normalized_checks = []
    for item in checks:
        if not isinstance(item, dict) or not isinstance(item.get("name"), str) or not isinstance(item.get("status"), str):
            errors.append("check-runs: malformed check-run record")
            continue
        normalized_checks.append({
            "name": item["name"], "status": item["status"],
            "conclusion": item.get("conclusion"), "details_url": item.get("details_url"),
        })
    normalized_statuses = []
    for context, item in sorted(latest.items()):
        state = item.get("state")
        if not isinstance(state, str):
            errors.append(f"commit-statuses: malformed state for context {context}")
            continue
        normalized_statuses.append({
            "context": context, "state": state,
            "updated_at": item.get("updated_at"), "target_url": item.get("target_url"),
        })

    return {
        "schema_version": "1.0", "provider": "github", "repository": repository,
        "commit_sha": commit_sha.lower(),
        "observed_at": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        "collection_complete": not errors, "check_runs": normalized_checks,
        "commit_statuses": normalized_statuses, "errors": errors,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repository", required=True, help="owner/name")
    parser.add_argument("--commit-sha", required=True, help="full 40-character SHA")
    parser.add_argument("--api-root", default=os.environ.get("GITHUB_API_ROOT", API_ROOT),
                        help="GitHub API root, including /api/v3 for GitHub Enterprise")
    parser.add_argument("--output", help="write JSON to this path instead of stdout")
    args = parser.parse_args()
    token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    try:
        observation = collect(args.repository, args.commit_sha, token, api_root=args.api_root)
    except (ValueError, CollectionError) as exc:
        observation = {
            "schema_version": "1.0", "provider": "github", "repository": args.repository,
            "commit_sha": args.commit_sha, "observed_at": datetime.now(timezone.utc).isoformat(),
            "collection_complete": False, "check_runs": [], "commit_statuses": [],
            "errors": [str(exc)],
        }
    rendered = json.dumps(observation, indent=2, sort_keys=True) + "\n"
    if args.output:
        with open(args.output, "w", encoding="utf-8") as stream:
            stream.write(rendered)
    else:
        sys.stdout.write(rendered)
    return 0 if observation["collection_complete"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
