#!/usr/bin/env python3
"""Read-only, credential-free public GitHub organization inventory.

Fetches every public repository page for the selected organizations. Any HTTP,
network, pagination, or response-shape error aborts the run; partial inventories
are never emitted as successful output. No repository contents are cloned or
executed, and no provider state is modified.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import datetime, timezone
from urllib.error import HTTPError, URLError
from urllib.parse import urlparse
from urllib.request import Request, urlopen

API_ROOT = "https://api.github.com"
ORGANIZATIONS = ("akamai-developers", "linode")
NEXT_LINK = re.compile(r'<([^>]+)>;\s*rel="next"')


class InventoryError(RuntimeError):
    pass


def _fetch_page(url: str, opener=urlopen) -> tuple[list[dict], str | None]:
    parsed = urlparse(url)
    if parsed.scheme != "https" or parsed.netloc != "api.github.com":
        raise InventoryError(f"refusing unexpected pagination URL: {url}")
    request = Request(
        url,
        headers={
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "fsa-read-only-org-inventory",
        },
    )
    try:
        with opener(request, timeout=30) as response:
            payload = json.loads(response.read().decode("utf-8"))
            link_header = response.headers.get("Link", "")
    except (HTTPError, URLError, TimeoutError, OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise InventoryError(f"failed to retrieve {url}: {exc}") from exc
    if not isinstance(payload, list):
        raise InventoryError(f"expected repository array from {url}")
    next_match = NEXT_LINK.search(link_header)
    next_url = next_match.group(1) if next_match else None
    return payload, next_url


def inventory_organization(org: str, opener=urlopen) -> list[dict]:
    if org not in ORGANIZATIONS:
        raise InventoryError(f"organization is outside the configured scope: {org}")
    url = f"{API_ROOT}/orgs/{org}/repos?type=public&per_page=100&page=1&sort=full_name&direction=asc"
    seen_urls: set[str] = set()
    repos: list[dict] = []
    while url:
        if url in seen_urls:
            raise InventoryError(f"pagination loop detected at {url}")
        seen_urls.add(url)
        page, next_url = _fetch_page(url, opener=opener)
        for item in page:
            if not isinstance(item, dict):
                raise InventoryError(f"non-object repository record returned by {url}")
            full_name = item.get("full_name")
            if not isinstance(full_name, str) or not full_name.startswith(f"{org}/"):
                raise InventoryError(f"invalid repository identity returned by {url}")
            if item.get("private") is not False:
                raise InventoryError(f"repository {full_name} is not confirmed public")
            size_kb = item.get("size")
            if isinstance(size_kb, bool) or not isinstance(size_kb, int) or size_kb < 0:
                raise InventoryError(f"repository {full_name} has an invalid GitHub API size value")
            license_data = item.get("license")
            if license_data is not None and not isinstance(license_data, dict):
                raise InventoryError(f"repository {full_name} has malformed license metadata")
            topics = item.get("topics") or []
            if not isinstance(topics, list) or any(not isinstance(topic, str) for topic in topics):
                raise InventoryError(f"repository {full_name} has malformed topics metadata")
            repos.append({
                "full_name": full_name,
                "name": item.get("name"),
                "description": item.get("description"),
                "html_url": item.get("html_url"),
                "default_branch": item.get("default_branch"),
                "visibility": item.get("visibility"),
                "archived": item.get("archived"),
                "fork": item.get("fork"),
                "size_kb": size_kb,
                "updated_at": item.get("updated_at"),
                "license_spdx": license_data.get("spdx_id") if license_data else None,
                "topics": sorted(topics),
            })
        if next_url:
            next_parsed = urlparse(next_url)
            if next_parsed.scheme != "https" or next_parsed.netloc != "api.github.com":
                raise InventoryError(f"pagination escaped api.github.com: {next_url}")
            if next_parsed.path != f"/orgs/{org}/repos":
                raise InventoryError(f"pagination changed organization endpoint: {next_url}")
        url = next_url
    return sorted(repos, key=lambda repo: repo["full_name"].casefold())


def build_inventory(organizations=ORGANIZATIONS, opener=urlopen) -> dict:
    if not organizations or any(org not in ORGANIZATIONS for org in organizations):
        raise InventoryError("select one or more configured organizations")
    results = []
    for org in organizations:
        repos = inventory_organization(org, opener=opener)
        results.append({"organization": org, "repository_count": len(repos), "repositories": repos})
    return {
        "inventory_version": "1.0.0",
        "retrieved_at_utc": datetime.now(timezone.utc).isoformat(),
        "source": "GitHub public organization repositories REST endpoint",
        "read_only": True,
        "organizations": results,
        "total_repositories": sum(group["repository_count"] for group in results),
        "limitations": [
            "Search/index completeness is not used as a substitute for API pagination.",
            "This inventory does not verify source commit SHAs, licenses, provenance, LFS, submodules, or destination collisions.",
            "Inventory output is not an import allowlist and does not authorize cloning or publishing.",
        ],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--organization", action="append", choices=ORGANIZATIONS, dest="organizations")
    parser.add_argument("--output", help="write JSON to this local path; stdout when omitted")
    args = parser.parse_args()
    try:
        result = build_inventory(args.organizations or ORGANIZATIONS)
        rendered = json.dumps(result, indent=2, sort_keys=True) + "\n"
        if args.output:
            with open(args.output, "w", encoding="utf-8") as stream:
                stream.write(rendered)
        else:
            sys.stdout.write(rendered)
    except (InventoryError, OSError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
