#!/usr/bin/env python3
"""Read-only, paginated owner/group repository inventory for FSA identity audits.

The command issues GET requests only, normalizes immutable provider IDs, and
never changes registries or repository state. Output contains metadata only.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from typing import Any
from urllib.parse import quote, urljoin, urlsplit
from urllib.request import Request, urlopen
from urllib.error import HTTPError, URLError

from repository_identity_resolver import normalize_provider_record
from repository_identity_provider_discovery import (
    DEFAULT_API_ROOTS, TOKEN_ENV, DiscoveryError, _validate_api_root,
)


def _get(url: str, provider: str, token: str, timeout: int = 30) -> tuple[Any, dict[str, str]]:
    headers = {"Accept": "application/json", "User-Agent": "FSA-Repository-Identity-Resolver/1"}
    if token:
        headers["PRIVATE-TOKEN" if provider == "gitlab" else "Authorization"] = (
            token if provider == "gitlab" else "Bearer " + token
        )
    request = Request(url, headers=headers, method="GET")
    try:
        with urlopen(request, timeout=timeout) as response:
            payload = json.loads(response.read().decode("utf-8"))
            return payload, {k.lower(): v for k, v in response.headers.items()}
    except HTTPError as exc:
        if exc.code in {403, 429}:
            retry = exc.headers.get("Retry-After") or exc.headers.get("RateLimit-Reset")
            hint = f" (retry hint: {retry})" if retry and re.fullmatch(r"[0-9]{1,10}", retry) else ""
            raise DiscoveryError(f"provider rate limit or access restriction: HTTP {exc.code}{hint}") from None
        raise DiscoveryError(f"provider request failed: HTTP {exc.code}") from None
    except (URLError, TimeoutError, UnicodeDecodeError, json.JSONDecodeError):
        raise DiscoveryError("provider request failed (transport, timeout, or invalid JSON)") from None


def _github_next(link_header: str | None) -> str | None:
    if not link_header:
        return None
    for part in link_header.split(","):
        match = re.match(r'\s*<([^>]+)>\s*;\s*rel="([^"]+)"', part)
        if match and match.group(2) == "next":
            return match.group(1)
    return None


def _same_api_origin(candidate: str, root: str, provider: str) -> str:
    parsed, base = urlsplit(candidate), urlsplit(root)
    if parsed.scheme != "https" or parsed.netloc != base.netloc or parsed.username or parsed.password:
        raise DiscoveryError("provider pagination link escaped the validated HTTPS API origin")
    prefix = "/repos/" if provider == "github" else "/api/v4/"
    if provider == "github" and not parsed.path.startswith("/"):
        raise DiscoveryError("invalid GitHub pagination path")
    if provider == "gitlab" and not parsed.path.startswith(prefix):
        raise DiscoveryError("invalid GitLab pagination path")
    return candidate


def discover_scope(provider: str, scope: str, api_root: str | None = None,
                   token: str | None = None, max_pages: int = 50) -> dict[str, Any]:
    provider = provider.lower()
    if provider not in DEFAULT_API_ROOTS:
        raise DiscoveryError("provider must be github or gitlab")
    if not 1 <= max_pages <= 100:
        raise DiscoveryError("max_pages must be between 1 and 100")
    root = _validate_api_root(provider, api_root or DEFAULT_API_ROOTS[provider])
    scope = scope.strip().strip("/")
    if not scope or any(part in {".", ".."} for part in scope.split("/")):
        raise DiscoveryError("scope must be a qualified owner or group path")
    secret = token if token is not None else os.environ.get(TOKEN_ENV[provider], "")

    if provider == "github":
        if "/" in scope:
            raise DiscoveryError("GitHub scope must be one user or organization login")
        owner, _ = _get(f"{root}/users/{quote(scope, safe='')}", provider, secret)
        owner_type = owner.get("type") if isinstance(owner, dict) else None
        if owner_type not in {"User", "Organization"}:
            raise DiscoveryError("GitHub owner type could not be established")
        endpoint = f"{root}/{'orgs' if owner_type == 'Organization' else 'users'}/{quote(scope, safe='')}/repos?type=all&per_page=100&page=1"
    else:
        endpoint = f"{root}/groups/{quote(scope, safe='')}/projects?include_subgroups=true&with_shared=false&per_page=100&page=1"

    records: list[dict[str, Any]] = []
    seen: set[tuple[str, str, str]] = set()
    pages = 0
    next_url: str | None = endpoint
    truncated = False
    while next_url and pages < max_pages:
        next_url = _same_api_origin(next_url, root, provider)
        payload, headers = _get(next_url, provider, secret)
        if not isinstance(payload, list):
            raise DiscoveryError("provider returned an unexpected repository collection")
        for item in payload:
            if not isinstance(item, dict):
                continue
            record = normalize_provider_record(provider, urlsplit(root).hostname or "", item)
            identity = record["identity"]
            key = (identity["provider"], identity["host"], str(identity["repository_id"]))
            if key in seen:
                continue
            seen.add(key)
            records.append(record)
        pages += 1
        if provider == "github":
            next_url = _github_next(headers.get("link"))
        else:
            page = headers.get("x-next-page", "").strip()
            if page:
                # Construct the next URL from the already validated endpoint; do not
                # trust an arbitrary URL supplied by the provider.
                base_endpoint = endpoint.split("&page=", 1)[0]
                next_url = f"{base_endpoint}&page={quote(page, safe='')}"
            else:
                next_url = None
    if next_url:
        truncated = True
    return {
        "status": "partial" if truncated else "complete",
        "provider": provider,
        "scope": scope,
        "pages_read": pages,
        "repositories_observed": len(records),
        "records": records,
        "pagination_truncated": truncated,
        "writes_performed": False,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--provider", required=True, choices=("github", "gitlab"))
    parser.add_argument("--scope", required=True, help="GitHub user/org login or GitLab group path")
    parser.add_argument("--api-root", help="Optional HTTPS API root (GitLab self-managed supported)")
    parser.add_argument("--token-env", help="Override token environment variable name")
    parser.add_argument("--max-pages", type=int, default=50)
    args = parser.parse_args(argv)
    token = os.environ.get(args.token_env, "") if args.token_env else None
    try:
        result = discover_scope(args.provider, args.scope, args.api_root, token, args.max_pages)
    except (DiscoveryError, ValueError, KeyError) as exc:
        print(json.dumps({"status": "needs-review", "reason": str(exc), "writes_performed": False}), file=sys.stderr)
        return 1
    print(json.dumps(result, indent=2, sort_keys=True))
    return 2 if result["pagination_truncated"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
