#!/usr/bin/env python3
"""Offline-first validator and planner for OpenDeer discovery records.

This module deliberately performs no network requests and never writes to a
forge. It consumes exported/supplied JSON records and emits deterministic,
review-only plans.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

ENGINE_ID = "agnostic-opendeer-engine"
ALLOWED_CONTRIBUTION_TYPES = {"invitation", "pull_request", "review", "selection"}
ALLOWED_STATUSES = {"observed", "invited", "submitted", "reviewed", "closed"}
REPO_URL = re.compile(r"^https://github\.com/[^/\s]+/[^/\s#?]+/?$")


class OpenDeerError(ValueError):
    """Invalid or unsafe OpenDeer input."""


def _https_url(value: Any, field: str) -> str:
    if not isinstance(value, str):
        raise OpenDeerError(f"{field} must be a URL string")
    parsed = urlparse(value)
    if parsed.scheme != "https" or not parsed.netloc or parsed.username or parsed.password:
        raise OpenDeerError(f"{field} must be an absolute HTTPS URL without credentials")
    return value.rstrip("/")


def validate_project(record: Any) -> dict[str, Any]:
    if not isinstance(record, dict):
        raise OpenDeerError("project record must be an object")
    required = ("project_id", "name", "repository_url")
    for key in required:
        if not isinstance(record.get(key), str) or not record[key].strip():
            raise OpenDeerError(f"{key} must be a non-empty string")
    repository_url = _https_url(record["repository_url"], "repository_url")
    if not REPO_URL.fullmatch(repository_url + ("/" if not repository_url.endswith("/") else "")):
        raise OpenDeerError("repository_url must identify a GitHub owner/repository")
    source_url = _https_url(record.get("source_url", "https://opendeer.net/en/"), "source_url")
    if urlparse(source_url).hostname not in {"opendeer.net", "www.opendeer.net"}:
        raise OpenDeerError("source_url must belong to the OpenDeer website")
    topics = record.get("topics", [])
    if not isinstance(topics, list) or any(not isinstance(x, str) or not x.strip() for x in topics):
        raise OpenDeerError("topics must be an array of non-empty strings")
    return {
        "project_id": record["project_id"].strip(),
        "name": record["name"].strip(),
        "repository_url": repository_url,
        "source_url": source_url,
        "topics": sorted({item.strip() for item in topics}),
        "provenance": "externally-supplied",
        "trust": "unverified",
    }


def validate_contribution(record: Any) -> dict[str, Any]:
    if not isinstance(record, dict):
        raise OpenDeerError("contribution record must be an object")
    for key in ("event_id", "repository_url", "event_type", "status"):
        if not isinstance(record.get(key), str) or not record[key].strip():
            raise OpenDeerError(f"{key} must be a non-empty string")
    repository_url = _https_url(record["repository_url"], "repository_url")
    if not REPO_URL.fullmatch(repository_url + ("/" if not repository_url.endswith("/") else "")):
        raise OpenDeerError("repository_url must identify a GitHub owner/repository")
    if record["event_type"] not in ALLOWED_CONTRIBUTION_TYPES:
        raise OpenDeerError("unsupported contribution event_type")
    if record["status"] not in ALLOWED_STATUSES:
        raise OpenDeerError("unsupported contribution status")
    external_reference = record.get("external_reference")
    if external_reference is not None:
        external_reference = _https_url(external_reference, "external_reference")
    # External claims are evidence only. They never constitute FSA approval.
    return {
        "event_id": record["event_id"].strip(),
        "repository_url": repository_url,
        "event_type": record["event_type"],
        "status": record["status"],
        "actor": record.get("actor") if isinstance(record.get("actor"), str) else None,
        "external_reference": external_reference,
        "approval": False,
        "requires_independent_review": True,
    }


def build_plan(payload: Any) -> dict[str, Any]:
    if not isinstance(payload, dict):
        raise OpenDeerError("input document must be an object")
    projects = payload.get("projects", [])
    contributions = payload.get("contributions", [])
    if not isinstance(projects, list) or not isinstance(contributions, list):
        raise OpenDeerError("projects and contributions must be arrays")
    normalized_projects = [validate_project(item) for item in projects]
    normalized_contributions = [validate_contribution(item) for item in contributions]
    project_ids = [item["project_id"] for item in normalized_projects]
    if len(project_ids) != len(set(project_ids)):
        raise OpenDeerError("project_id values must be unique")
    repository_ids = [item["repository_url"].casefold() for item in normalized_projects]
    if len(repository_ids) != len(set(repository_ids)):
        raise OpenDeerError("duplicate repository identities require upstream reconciliation before planning")
    event_ids = [item["event_id"] for item in normalized_contributions]
    if len(event_ids) != len(set(event_ids)):
        raise OpenDeerError("event_id values must be unique")
    return {
        "schema_version": 1,
        "engine": ENGINE_ID,
        "mode": "plan_only",
        "network_accessed": False,
        "remote_writes_performed": False,
        "projects": sorted(normalized_projects, key=lambda item: item["project_id"]),
        "contributions": sorted(normalized_contributions, key=lambda item: item["event_id"]),
        "actions": [],
        "review_required": bool(normalized_contributions),
        "notes": [
            "Discovery records are externally supplied and remain unverified.",
            "No OpenDeer API, feed, or scraping behavior is assumed.",
            "Contribution events are evidence, never authorization or approval.",
        ],
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("validate", "plan"))
    parser.add_argument("--input", type=Path, required=True, help="JSON export or fixture")
    parser.add_argument("--output", type=Path, help="Optional output JSON path")
    args = parser.parse_args(argv)
    try:
        payload = json.loads(args.input.read_text(encoding="utf-8"))
        plan = build_plan(payload)
    except (OSError, json.JSONDecodeError, OpenDeerError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2
    rendered = json.dumps(plan, indent=2, sort_keys=True) + "\n"
    if args.command == "validate":
        print(f"Valid OpenDeer input: {len(plan['projects'])} project(s), {len(plan['contributions'])} contribution event(s)")
    elif args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(rendered, encoding="utf-8")
        print(f"WROTE {args.output}")
    else:
        print(rendered, end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
