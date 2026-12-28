#!/usr/bin/env python3
"""Read-only GitHub pull-request evidence collector.

This module performs bounded GET requests only. It never executes repository
code, submits reviews, writes to a forge, or grants authorization. GitHub
account identity is not proof of a natural person's identity or independence.
"""
from __future__ import annotations

import json
import os
import re
import urllib.error
import urllib.parse
import urllib.request
from typing import Any, Callable

API = "https://api.github.com"
MAX_PAGES = 20
PER_PAGE = 100
REPO_RE = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")
SHA_RE = re.compile(r"^[0-9a-f]{40}$|^[0-9a-f]{64}$")


class EvidenceCollectionError(ValueError):
    """Raised when provider evidence is incomplete or inconsistent."""


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """Refuse redirects so bearer credentials cannot leave the fixed API host."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def _default_get(url: str, token: str | None) -> tuple[Any, str | None]:
    headers = {
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": "FSA-independent-review-evidence/0.1",
    }
    if token:
        headers["Authorization"] = f"Bearer {token}"
    request = urllib.request.Request(url, headers=headers, method="GET")
    try:
        opener = urllib.request.build_opener(_NoRedirect())
        with opener.open(request, timeout=20) as response:
            payload = json.loads(response.read().decode("utf-8"))
            return payload, response.headers.get("Link")
    except urllib.error.HTTPError as exc:
        if 300 <= exc.code < 400:
            raise EvidenceCollectionError("github_api_redirect_refused") from exc
        raise EvidenceCollectionError("github_api_read_failed") from exc
    except (urllib.error.URLError, TimeoutError, UnicodeError, json.JSONDecodeError) as exc:
        raise EvidenceCollectionError("github_api_read_failed") from exc


def _next_url(link_header: str | None) -> str | None:
    if not link_header:
        return None
    for part in link_header.split(","):
        match = re.match(r'\s*<([^>]+)>;\s*rel="next"', part)
        if match:
            return match.group(1)
    return None


def _safe_api_url(url: str) -> None:
    parsed = urllib.parse.urlparse(url)
    if parsed.scheme != "https" or parsed.netloc != "api.github.com":
        raise EvidenceCollectionError("pagination_url_outside_github_api")


def _read_json(
    url: str,
    token: str | None,
    get_json: Callable[[str, str | None], tuple[Any, str | None]],
) -> Any:
    _safe_api_url(url)
    payload, _ = get_json(url, token)
    return payload


def _read_pages(
    url: str,
    token: str | None,
    get_json: Callable[[str, str | None], tuple[Any, str | None]],
) -> list[dict]:
    values: list[dict] = []
    seen: set[str] = set()
    current: str | None = url
    for _ in range(MAX_PAGES):
        if current is None:
            return values
        _safe_api_url(current)
        if current in seen:
            raise EvidenceCollectionError("github_pagination_loop")
        seen.add(current)
        payload, link = get_json(current, token)
        if not isinstance(payload, list) or any(not isinstance(item, dict) for item in payload):
            raise EvidenceCollectionError("github_collection_response_invalid")
        values.extend(payload)
        current = _next_url(link)
    if current is not None:
        raise EvidenceCollectionError("github_pagination_limit_exceeded")
    return values


def _read_check_runs(
    url: str,
    token: str | None,
    get_json: Callable[[str, str | None], tuple[Any, str | None]],
) -> list[dict]:
    values: list[dict] = []
    seen: set[str] = set()
    current: str | None = url
    for _ in range(MAX_PAGES):
        if current is None:
            return values
        _safe_api_url(current)
        if current in seen:
            raise EvidenceCollectionError("github_pagination_loop")
        seen.add(current)
        payload, link = get_json(current, token)
        if not isinstance(payload, dict) or not isinstance(payload.get("check_runs"), list):
            raise EvidenceCollectionError("check_runs_response_invalid")
        if any(not isinstance(item, dict) for item in payload["check_runs"]):
            raise EvidenceCollectionError("check_run_record_invalid")
        values.extend(payload["check_runs"])
        current = _next_url(link)
    if current is not None:
        raise EvidenceCollectionError("github_pagination_limit_exceeded")
    return values


def _actor(user: Any) -> dict:
    if not isinstance(user, dict):
        return {"account_id": None, "login": None, "account_type": "unknown", "account_identity_verified": False, "natural_person_verified": False}
    account_id = user.get("id")
    login = user.get("login")
    account_type = user.get("type")
    known = type(account_id) is int and account_id > 0 and isinstance(login, str) and bool(login) and account_type in ("User", "Bot")
    return {
        "account_id": account_id if type(account_id) is int else None,
        "login": login if isinstance(login, str) else None,
        "account_type": account_type if account_type in ("User", "Bot") else "unknown",
        "account_identity_verified": bool(known),
        "natural_person_verified": False,
    }


def collect_pull_request(
    repository: str,
    number: int,
    *,
    token: str | None = None,
    get_json: Callable[[str, str | None], tuple[Any, str | None]] = _default_get,
) -> dict:
    """Collect provider records and bind them to one unchanged PR head.

    The optional token is read-only and is sent only to api.github.com. If no
    token is supplied, public endpoint access may be rate-limited or incomplete.
    """
    if not isinstance(repository, str) or not REPO_RE.fullmatch(repository):
        raise EvidenceCollectionError("repository_must_be_owner_repo")
    if type(number) is not int or number < 1:
        raise EvidenceCollectionError("pull_request_number_must_be_positive_integer")
    if token is None:
        token = os.environ.get("GITHUB_TOKEN")
    root = f"{API}/repos/{repository}/pulls/{number}"
    initial = _read_json(root, token, get_json)
    if not isinstance(initial, dict):
        raise EvidenceCollectionError("pull_request_response_invalid")
    head = (initial.get("head") or {}).get("sha")
    base = (initial.get("base") or {}).get("sha")
    if not isinstance(head, str) or not SHA_RE.fullmatch(head) or not isinstance(base, str) or not SHA_RE.fullmatch(base):
        raise EvidenceCollectionError("pull_request_revision_missing_or_invalid")

    commits = _read_pages(f"{root}/commits?per_page={PER_PAGE}", token, get_json)
    reviews = _read_pages(f"{root}/reviews?per_page={PER_PAGE}", token, get_json)
    files = _read_pages(f"{root}/files?per_page={PER_PAGE}", token, get_json)
    checks_url = f"{API}/repos/{repository}/commits/{head}/check-runs?per_page={PER_PAGE}"
    check_runs = _read_check_runs(checks_url, token, get_json)

    # Re-read the PR after pagination to reject evidence collected across a head move.
    final = _read_json(root, token, get_json)
    final_head = ((final.get("head") or {}).get("sha")) if isinstance(final, dict) else None
    final_base = ((final.get("base") or {}).get("sha")) if isinstance(final, dict) else None
    if final_head != head:
        raise EvidenceCollectionError("pull_request_head_changed_during_collection")
    if final_base != base:
        raise EvidenceCollectionError("pull_request_base_changed_during_collection")

    author = _actor(initial.get("user"))
    contributors = []
    for commit in commits:
        actor = _actor(commit.get("author"))
        if not actor["account_identity_verified"]:
            raise EvidenceCollectionError("commit_contributor_identity_unverifiable")
        contributors.append(actor)
    unique_contributors = {item["account_id"]: item for item in contributors}
    review_records = []
    for review in reviews:
        actor = _actor(review.get("user"))
        review_records.append({
            "review_id": review.get("id"),
            "reviewer": actor,
            "state": str(review.get("state") or "").lower() or None,
            "commit_sha": review.get("commit_id"),
            "submitted_at": review.get("submitted_at"),
            "dismissed": str(review.get("state") or "").lower() == "dismissed",
            "provider": "github",
            "source_url": review.get("html_url"),
        })
    check_records = []
    for check in check_runs:
        check_records.append({
            "check_run_id": check.get("id"),
            "name": check.get("name"),
            "status": check.get("status"),
            "conclusion": check.get("conclusion"),
            "head_sha": check.get("head_sha"),
            "provider": "github",
            "source_url": check.get("html_url"),
        })
    filenames = [item.get("filename") for item in files]
    if any(not isinstance(name, str) or not name for name in filenames):
        raise EvidenceCollectionError("changed_file_manifest_incomplete")
    if len(set(filenames)) != len(filenames):
        raise EvidenceCollectionError("changed_file_manifest_contains_duplicates")

    return {
        "schema_version": 1,
        "provider": "github",
        "repository": repository,
        "pull_request_number": number,
        "base_sha": base,
        "head_sha": head,
        "author": author,
        "contributors": [unique_contributors[key] for key in sorted(unique_contributors)],
        "changed_files": sorted(filenames),
        "reviews": review_records,
        "check_runs": check_records,
        "required_checks_policy": "unknown",
        "branch_protection_evidence_collected": False,
        "natural_person_identity_verified": False,
        "provider_evidence_verified_by_engine": True,
        "evidence_scope": "github_api_read_only_records",
        "limitations": [
            "GitHub account identity does not prove a natural person's identity or control of an account.",
            "Required-check policy and branch protection were not established by this collector.",
            "Team membership, delegated identity, and organization policy are not evaluated.",
            "This packet is evidence only and grants no review approval or authorization.",
        ],
        "execution_enabled": False,
        "authorization_granted": False,
        "side_effects": "GET_only",
    }
