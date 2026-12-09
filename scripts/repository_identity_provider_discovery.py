#!/usr/bin/env python3
"""Read-only GitHub/GitLab repository discovery for the FSA identity resolver.

Only repository metadata GET requests are issued. Tokens are read from the
environment and are never included in output, errors, or generated evidence.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urljoin, urlsplit
from urllib.request import Request, urlopen

from repository_identity_resolver import normalize_provider_record


DEFAULT_API_ROOTS = {
    "github": "https://api.github.com",
    "gitlab": "https://gitlab.com/api/v4",
}
TOKEN_ENV = {"github": "FSA_GITHUB_TOKEN", "gitlab": "FSA_GITLAB_TOKEN"}


class DiscoveryError(RuntimeError):
    """A provider lookup failed without exposing credentials."""


def _validate_api_root(provider: str, api_root: str) -> str:
    parsed = urlsplit(api_root)
    if parsed.scheme != "https" or not parsed.netloc or parsed.username or parsed.password:
        raise DiscoveryError("API root must be an HTTPS URL without embedded credentials")
    expected = "api.github.com" if provider == "github" else None
    if expected and parsed.hostname != expected:
        raise DiscoveryError("GitHub API root must use api.github.com")
    if provider == "gitlab" and parsed.hostname not in {"gitlab.com"}:
        # Self-managed GitLab is opt-in via an explicit HTTPS API root.
        if not parsed.hostname:
            raise DiscoveryError("GitLab API root has no host")
    return api_root.rstrip("/")


def _request_json(url: str, token: str, provider: str, timeout: int = 20) -> tuple[Any, dict[str, str]]:
    headers = {"Accept": "application/json", "User-Agent": "FSA-Repository-Identity-Resolver/1"}
    if token:
        headers["PRIVATE-TOKEN" if provider == "gitlab" else "Authorization"] = token if provider == "gitlab" else "Bearer " + token
    request = Request(url, headers=headers, method="GET")
    try:
        with urlopen(request, timeout=timeout) as response:
            raw = response.read()
            return json.loads(raw.decode("utf-8")), {k.lower(): v for k, v in response.headers.items()}
    except HTTPError as exc:
        # Do not echo provider response bodies: they can contain sensitive metadata.
        if exc.code in {403, 429}:
            retry = exc.headers.get("Retry-After") or exc.headers.get("RateLimit-Reset")
            suffix = f" (retry hint: {retry})" if retry and re.fullmatch(r"[0-9]{1,10}", retry) else ""
            raise DiscoveryError(f"provider rate limit or access restriction: HTTP {exc.code}{suffix}") from None
        raise DiscoveryError(f"provider request failed: HTTP {exc.code}") from None
    except (URLError, TimeoutError, UnicodeDecodeError, json.JSONDecodeError):
        raise DiscoveryError("provider request failed (transport, timeout, or invalid JSON)") from None


def discover_repository(provider: str, locator: str, api_root: str | None = None,
                        token: str | None = None) -> dict[str, Any]:
    """Fetch one repository by owner/name or GitLab namespace/project path."""
    provider = provider.lower()
    if provider not in DEFAULT_API_ROOTS:
        raise DiscoveryError("provider must be github or gitlab")
    root = _validate_api_root(provider, api_root or DEFAULT_API_ROOTS[provider])
    locator = locator.strip().strip("/")
    if not locator or any(part in {".", ".."} for part in locator.split("/")):
        raise DiscoveryError("repository locator must be a qualified owner/name or namespace/project path")
    if provider == "github":
        if len(locator.split("/")) != 2:
            raise DiscoveryError("GitHub locator must be OWNER/REPOSITORY")
        endpoint = f"{root}/repos/{quote(locator, safe='/')}"
    else:
        endpoint = f"{root}/projects/{quote(locator, safe='')}"
    secret = token if token is not None else os.environ.get(TOKEN_ENV[provider], "")
    payload, _headers = _request_json(endpoint, secret, provider)
    return normalize_provider_record(provider, urlsplit(root).hostname or "", payload)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--provider", required=True, choices=("github", "gitlab"))
    parser.add_argument("--repository", required=True, help="OWNER/REPOSITORY or GitLab namespace/project")
    parser.add_argument("--api-root", help="Optional HTTPS API root (GitLab self-managed supported)")
    parser.add_argument("--token-env", help="Override token environment variable name")
    args = parser.parse_args(argv)
    if args.token_env:
        token = os.environ.get(args.token_env, "")
    else:
        token = None
    try:
        record = discover_repository(args.provider, args.repository, args.api_root, token)
    except (DiscoveryError, ValueError) as exc:
        print(json.dumps({"status": "needs-review", "reason": str(exc), "writes_performed": False}), file=sys.stderr)
        return 1
    print(json.dumps({"status": "observed", "record": record, "writes_performed": False}, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
