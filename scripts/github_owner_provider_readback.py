#!/usr/bin/env python3
"""Read-only GitHub repository/owner metadata collector for FSA enrollment.

This collector verifies provider-reported repository identity and, for forks,
the provider-reported parent relationship. It does NOT prove human consent,
delegation, role, or clone provenance, and its output must not be treated as
an owner-policy enrollment or authorization.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from datetime import datetime, timezone
from urllib.error import HTTPError, URLError
from urllib.request import HTTPRedirectHandler, Request, build_opener


API_ROOT = "https://api.github.com"
NAME_RE = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")


class ProviderError(RuntimeError):
    pass


class _NoRedirect(HTTPRedirectHandler):
    """Never follow redirects while an authorization header may be present."""

    def redirect_request(self, request, response, code, message, headers, new_url):
        return None


def _repo_name(value: str) -> str:
    if (
        not isinstance(value, str)
        or not NAME_RE.fullmatch(value)
        or value.count("/") != 1
        or any(part in {".", ".."} for part in value.split("/"))
    ):
        raise ValueError("repository must be a safe owner/name locator")
    return value


def github_get(repository: str, token: str | None = None) -> dict:
    repository = _repo_name(repository)
    url = f"{API_ROOT}/repos/{repository}"
    headers = {
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": "FSA-owner-evidence-readback/1.0",
    }
    if token:
        headers["Authorization"] = f"Bearer {token}"
    request = Request(url, headers=headers, method="GET")
    opener = build_opener(_NoRedirect())
    try:
        with opener.open(request, timeout=20) as response:
            final_url = response.geturl()
            if not final_url.startswith(API_ROOT + "/"):
                raise ProviderError("provider response left the trusted GitHub API host")
            payload = json.loads(response.read().decode("utf-8"))
    except HTTPError as exc:
        if 300 <= exc.code < 400:
            raise ProviderError("GitHub API redirect refused; credentials were not forwarded") from exc
        raise ProviderError(f"GitHub API returned HTTP {exc.code}") from exc
    except (URLError, TimeoutError, json.JSONDecodeError, UnicodeDecodeError) as exc:
        raise ProviderError(f"GitHub metadata read failed: {type(exc).__name__}") from exc
    if not isinstance(payload, dict):
        raise ProviderError("GitHub API returned a non-object repository payload")
    owner = payload.get("owner")
    if not isinstance(owner, dict) or not payload.get("id") or not owner.get("id"):
        raise ProviderError("repository response lacks immutable repository/owner IDs")
    if payload.get("full_name", "").casefold() != repository.casefold():
        raise ProviderError("provider repository identity does not match requested locator")
    if owner.get("type") not in {"User", "Organization"} or not owner.get("login"):
        raise ProviderError("provider repository owner type or login is invalid")
    return payload


def collect(repository: str, relationship: str, source_repository: str | None = None,
            token: str | None = None) -> dict:
    repository = _repo_name(repository)
    if relationship not in {"standalone", "fork", "clone"}:
        raise ValueError("relationship must be standalone, fork, or clone")
    if relationship in {"fork", "clone"} and not source_repository:
        raise ValueError("fork and clone require --source-repository")
    if relationship == "standalone" and source_repository:
        raise ValueError("standalone repositories cannot specify a source repository")

    if source_repository:
        source_repository = _repo_name(source_repository)

    target = github_get(repository, token)
    source = github_get(source_repository, token) if source_repository else None
    parent = target.get("parent") if isinstance(target.get("parent"), dict) else None

    source_result = None
    relationship_verified = False
    if source:
        source_result = {
            "requested_locator": source_repository,
            "repository_id": source.get("id"),
            "full_name": source.get("full_name"),
            "owner_login": source["owner"]["login"],
            "owner_id": source["owner"]["id"],
        }
        if relationship == "fork":
            relationship_verified = bool(
                target.get("fork") is True
                and parent
                and str(parent.get("id")) == str(source.get("id"))
                and parent.get("full_name", "").casefold() == source.get("full_name", "").casefold()
            )
            if not relationship_verified:
                raise ProviderError("GitHub does not report the requested source as this fork's parent")
        # GitHub has no provider field proving that an arbitrary clone was
        # derived from a repository. A successful source read is provenance
        # context only, not proof of the clone relationship.

    return {
        "schema_version": "1.0",
        "evidence_type": "github_repository_owner_readback",
        "provider": "github",
        "host": "github.com",
        "collected_at": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        "read_only": True,
        "repository": {
            "repository_id": target["id"],
            "full_name": target["full_name"],
            "name": target["name"],
            "owner_type": target["owner"]["type"].lower(),
            "owner_login": target["owner"]["login"],
            "owner_id": target["owner"]["id"],
            "is_fork": target.get("fork") is True,
        },
        "relationship": relationship,
        "source": source_result,
        "source_relationship_verified": relationship_verified,
        "limitations": [
            "does_not_prove_owner_policy_acceptance",
            "does_not_prove_human_role_or_delegation",
            "does_not_prove_clone_derivation",
            "does_not_grant_review_exemption_or_authorization",
        ],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repository", required=True, help="GitHub owner/name")
    parser.add_argument("--relationship", required=True, choices=("standalone", "fork", "clone"))
    parser.add_argument("--source-repository", help="GitHub owner/name of source")
    parser.add_argument("--output", help="write JSON to this path instead of stdout")
    args = parser.parse_args()
    try:
        result = collect(args.repository, args.relationship, args.source_repository,
                         os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN"))
    except (ValueError, ProviderError) as exc:
        print(json.dumps({"status": "blocked", "error": str(exc)}, sort_keys=True))
        return 1
    rendered = json.dumps(result, indent=2, sort_keys=True) + "\n"
    if args.output:
        with open(args.output, "w", encoding="utf-8") as stream:
            stream.write(rendered)
    else:
        sys.stdout.write(rendered)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
