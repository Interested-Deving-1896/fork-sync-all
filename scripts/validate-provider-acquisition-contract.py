#!/usr/bin/env python3
"""Validate provider acquisition contract URL identity bindings offline.

This validator performs no network access and never downloads or executes source.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from urllib.parse import urlsplit

PROVIDER_ORIGINS = {
    "github": "https://api.github.com",
    "gitlab": "https://gitlab.com",
}
COMMIT_RE = re.compile(r"^(?:[0-9a-f]{40}|[0-9a-f]{64})$")


def parse_https_url(value: object, field: str) -> tuple[str, list[str]]:
    if not isinstance(value, str) or not value:
        raise ValueError(f"{field} must be a non-empty HTTPS URL")
    try:
        parsed = urlsplit(value)
        port = parsed.port
    except ValueError as exc:
        raise ValueError(f"{field} is malformed: {exc}") from exc
    if (parsed.scheme != "https" or not parsed.hostname or parsed.username is not None
            or parsed.password is not None or port is not None or parsed.query
            or parsed.fragment or parsed.hostname != parsed.hostname.lower()):
        raise ValueError(f"{field} must be canonical HTTPS without credentials, port, query, or fragment")
    if not parsed.path.startswith("/") or "//" in parsed.path or "%" in parsed.path:
        raise ValueError(f"{field} contains a non-canonical path")
    parts = parsed.path[1:].split("/")
    if any(part in ("", ".", "..") for part in parts):
        raise ValueError(f"{field} contains an unsafe path component")
    return parsed.hostname, parts


def validate_contract(doc: object) -> dict:
    if not isinstance(doc, dict):
        raise ValueError("contract must be a JSON object")
    provider = doc.get("provider")
    if provider not in PROVIDER_ORIGINS:
        raise ValueError("provider must be github or gitlab")
    if doc.get("provider_origin") != PROVIDER_ORIGINS[provider]:
        raise ValueError("provider_origin does not match the fixed provider origin")

    commit = doc.get("expected_commit")
    if not isinstance(commit, str) or not COMMIT_RE.fullmatch(commit):
        raise ValueError("expected_commit must be a full lowercase immutable commit ID")

    repo_host, repo_parts = parse_https_url(doc.get("repository_url"), "repository_url")
    archive_host, archive_parts = parse_https_url(doc.get("archive_url"), "archive_url")
    expected_host = "github.com" if provider == "github" else "gitlab.com"
    if repo_host != expected_host or archive_host != expected_host:
        raise ValueError("repository_url and archive_url must use the selected provider host")
    if provider == "github":
        if len(repo_parts) != 2 or not repo_parts[0] or not repo_parts[1]:
            raise ValueError("GitHub repository_url must identify exactly owner/repository")
        if repo_parts[1].endswith(".git"):
            raise ValueError("repository_url must omit the .git suffix")
        expected_archive = repo_parts + ["archive", commit + ".tar.gz"]
    else:
        if len(repo_parts) < 2 or repo_parts[-1].endswith(".git"):
            raise ValueError("GitLab repository_url must identify a canonical project path")
        project = repo_parts[-1]
        expected_archive = repo_parts + ["-", "archive", commit, f"{project}-{commit}.tar.gz"]
    if archive_parts != expected_archive:
        raise ValueError("archive_url path must bind exactly to repository_url and expected_commit")

    return {
        "schema_version": "1.0",
        "engine": "offline-provider-acquisition-contract-validator",
        "status": "contract_identity_validated_not_executed",
        "provider_identity_bound": True,
        "repository_identity_bound": True,
        "immutable_commit_bound": True,
        "network_accessed": False,
        "credentials_used": False,
        "archive_downloaded": False,
        "source_executed": False,
        "repository_writes_enabled": False,
        "mirror_propagation_enabled": False,
        "provenance_authenticated": False,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("contract", help="provider acquisition execution contract JSON")
    args = parser.parse_args()
    try:
        doc = json.loads(Path(args.contract).read_text(encoding="utf-8"))
        report = validate_contract(doc)
    except (OSError, json.JSONDecodeError, ValueError) as exc:
        print(f"provider-acquisition-contract: rejected ({exc})", file=sys.stderr)
        return 1
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
