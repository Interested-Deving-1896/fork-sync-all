"""Offline parser for Bugzilla references in GitHub PRs and GitLab MRs.

This module performs no network access and never changes provider records.
Only explicit BUG:/CCBUG: markers and URLs on caller-allowlisted Bugzilla
hosts are recognized. Results are provenance-bearing correlation candidates,
not authoritative links.
"""
from __future__ import annotations

import re
import urllib.parse
from collections import defaultdict
from typing import Any

_MARKER = re.compile(r"(?<![A-Z0-9_])(?:CCBUG|BUG)\s*:\s*(\d+)(?!\d)", re.IGNORECASE)
_URL = re.compile(r"https?://[^\s<>\])}]+", re.IGNORECASE)


def _positive_id(value: str) -> int | None:
    try:
        number = int(value)
    except (TypeError, ValueError):
        return None
    return number if number > 0 else None


def _url_bug_id(raw_url: str, allowed_hosts: set[str] | frozenset[str]) -> int | None:
    try:
        parsed = urllib.parse.urlsplit(raw_url.rstrip(".,;"))
        host = (parsed.hostname or "").lower().rstrip(".")
        allowed = {item.lower().rstrip(".") for item in allowed_hosts}
        if parsed.scheme != "https" or host not in allowed or parsed.username or parsed.password:
            return None
        query = urllib.parse.parse_qs(parsed.query)
        for key in ("id", "bug_id"):
            if key in query and len(query[key]) == 1:
                return _positive_id(query[key][0])
        match = re.fullmatch(r"/(?:bug|show_bug)/(\d+)", parsed.path.rstrip("/"))
        return _positive_id(match.group(1)) if match else None
    except (ValueError, TypeError):
        return None


def extract_bugzilla_references(text: str, allowed_hosts: set[str] | frozenset[str]) -> list[dict[str, Any]]:
    """Return unique report IDs with exact source spans and reference kinds."""
    if not isinstance(text, str) or not text:
        return []
    found: dict[int, list[dict[str, Any]]] = defaultdict(list)
    for match in _MARKER.finditer(text):
        bug_id = _positive_id(match.group(1))
        if bug_id is not None:
            found[bug_id].append({
                "kind": match.group(0).split(":")[0].upper(),
                "text": match.group(0),
                "start": match.start(),
                "end": match.end(),
            })
    for match in _URL.finditer(text):
        bug_id = _url_bug_id(match.group(0), allowed_hosts)
        if bug_id is not None:
            found[bug_id].append({
                "kind": "bugzilla_url",
                "text": match.group(0).rstrip(".,;"),
                "start": match.start(),
                "end": match.end(),
            })
    return [
        {"bug_id": bug_id, "evidence": evidence}
        for bug_id, evidence in sorted(found.items())
    ]


def reconcile_change_request(
    change_request: dict[str, Any],
    allowed_bugzilla_hosts: set[str] | frozenset[str],
) -> dict[str, Any]:
    """Correlate one normalized PR/MR snapshot without fetching or mutating data."""
    provider = str(change_request.get("provider", "")).lower()
    if provider not in {"github", "gitlab"}:
        raise ValueError("provider must be github or gitlab")
    number = change_request.get("number")
    if isinstance(number, bool) or not isinstance(number, int) or number <= 0:
        raise ValueError("change request number must be a positive integer")

    sources = []
    for field in ("title", "body"):
        value = change_request.get(field)
        if isinstance(value, str) and value:
            sources.append((field, value))
    commits = change_request.get("commits", [])
    if not isinstance(commits, list):
        raise ValueError("commits must be a list")
    for index, commit in enumerate(commits):
        if isinstance(commit, dict) and isinstance(commit.get("message"), str):
            sources.append((f"commit[{index}].message", commit["message"]))

    by_id: dict[int, list[dict[str, Any]]] = defaultdict(list)
    for source_name, value in sources:
        for item in extract_bugzilla_references(value, allowed_bugzilla_hosts):
            for evidence in item["evidence"]:
                by_id[item["bug_id"]].append({"source": source_name, **evidence})

    matches = [
        {
            "bug_id": bug_id,
            "relationship": "explicit_reference_candidate",
            "confidence": "explicit",
            "evidence": evidence,
        }
        for bug_id, evidence in sorted(by_id.items())
    ]
    return {
        "schema_version": 1,
        "provider": provider,
        "repository": str(change_request.get("repository", "")),
        "change_request_number": number,
        "change_request_url": str(change_request.get("url", "")),
        "matches": matches,
        "matched_bug_ids": [item["bug_id"] for item in matches],
        "executed": False,
        "remote_writes": False,
        "limitations": [
            "Explicit references only; semantic similarity and inferred links are not evaluated.",
            "A match is a correlation candidate, not proof that the Bugzilla issue is resolved.",
            "Only HTTPS URLs on caller-allowlisted Bugzilla hosts are accepted.",
        ],
    }
