#!/usr/bin/env python3
"""FSA's bounded, public, read-only Bugzilla query adapter.

This adapter deliberately has no API-key support and exposes GET-only queries.
It is separate from scripts/includes/bugzilla-api.sh, which supports authenticated
mutations for FSA's own Bugzilla workflows.
"""
from __future__ import annotations

import argparse
import json
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REGISTRY = ROOT / "config" / "bugzilla-readonly-sources.json"
FIELDS = (
    "id,summary,status,resolution,product,component,version,"
    "priority,severity,creation_time,last_change_time"
)
MAX_LIMIT = 50
TIMEOUT_SECONDS = 12


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise urllib.error.HTTPError(req.full_url, code, "redirects are disabled", headers, fp)


def load_source(source_id: str) -> dict:
    data = json.loads(REGISTRY.read_text(encoding="utf-8"))
    matches = [s for s in data.get("sources", []) if s.get("id") == source_id]
    if len(matches) != 1:
        raise ValueError(f"unknown or duplicate Bugzilla source: {source_id}")
    source = matches[0]
    parsed = urllib.parse.urlsplit(source["base_url"])
    if (
        parsed.scheme != "https"
        or parsed.username
        or parsed.password
        or parsed.hostname not in source["allowed_hosts"]
        or source.get("access") != "public_read_only"
        or source.get("mutations_enabled") is not False
    ):
        raise ValueError("source registry violates the public read-only HTTPS policy")
    return source


def build_url(source: dict, product: str, component: str | None,
              statuses: list[str], limit: int, offset: int) -> str:
    if not product.strip():
        raise ValueError("product is required; unbounded Bugzilla searches are not allowed")
    if not 1 <= limit <= MAX_LIMIT:
        raise ValueError(f"limit must be between 1 and {MAX_LIMIT}")
    if not 0 <= offset <= 10000:
        raise ValueError("offset must be between 0 and 10000")
    allowed_statuses = {"UNCONFIRMED", "NEW", "ASSIGNED", "REOPENED", "RESOLVED", "VERIFIED", "CLOSED"}
    if any(status not in allowed_statuses for status in statuses):
        raise ValueError("unsupported Bugzilla status")
    params: list[tuple[str, str]] = [
        ("product", product.strip()),
        ("limit", str(limit)),
        ("offset", str(offset)),
        ("include_fields", FIELDS),
    ]
    if component:
        params.append(("component", component.strip()))
    params.extend(("status", status) for status in statuses)
    return source["base_url"].rstrip("/") + "/rest/bug?" + urllib.parse.urlencode(params)


def query(source: dict, url: str) -> dict:
    parsed = urllib.parse.urlsplit(url)
    if parsed.scheme != "https" or parsed.hostname not in source["allowed_hosts"]:
        raise ValueError("request URL is outside the source HTTPS host allowlist")
    request = urllib.request.Request(
        url,
        headers={"Accept": "application/json", "User-Agent": "FSA-Bugzilla-ReadOnly/1"},
        method="GET",
    )
    opener = urllib.request.build_opener(NoRedirect)
    with opener.open(request, timeout=TIMEOUT_SECONDS) as response:
        if response.status != 200:
            raise RuntimeError(f"Bugzilla returned HTTP {response.status}")
        payload = json.loads(response.read(2_000_001).decode("utf-8"))
    bugs = payload.get("bugs")
    if not isinstance(bugs, list):
        raise ValueError("Bugzilla response did not contain a bugs array")
    if len(bugs) > MAX_LIMIT:
        raise ValueError("Bugzilla response exceeded the configured result limit")
    # Return only allowlisted fields; upstream summaries and metadata remain untrusted data.
    normalized = [
        {key: bug[key] for key in FIELDS.split(",") if key in bug}
        for bug in bugs
        if isinstance(bug, dict)
    ]
    return {"bugs": normalized, "count": len(normalized), "read_only": True}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", default="kde-bugzilla")
    parser.add_argument("--product", required=True)
    parser.add_argument("--component")
    parser.add_argument("--status", action="append", default=[])
    parser.add_argument("--limit", type=int, default=25)
    parser.add_argument("--offset", type=int, default=0)
    args = parser.parse_args()
    try:
        source = load_source(args.source)
        url = build_url(source, args.product, args.component, args.status, args.limit, args.offset)
        result = query(source, url)
        result["source_id"] = source["id"]
        result["source_url"] = source["base_url"]
        print(json.dumps(result, ensure_ascii=False, separators=(",", ":")))
        return 0
    except (OSError, ValueError, RuntimeError, urllib.error.URLError, json.JSONDecodeError) as exc:
        print(f"bugzilla-readonly-query: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
