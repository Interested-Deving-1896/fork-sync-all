#!/usr/bin/env python3
"""Validate read-only provider identity/ref/commit/archive evidence.

This stage validates metadata only. It never performs HTTP requests, downloads
archives, follows redirects, accesses credentials, extracts files, or mutates
repositories. Archive URLs are accepted only in canonical provider URL shapes.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import datetime
from pathlib import PurePosixPath
from urllib.parse import urlsplit

COMMIT = re.compile(r"^(?:[0-9a-f]{40}|[0-9a-f]{64})$")
SAFE_SEGMENT = re.compile(r"^[A-Za-z0-9_.-]+$")
SECRET_KEYS = {"token", "password", "secret", "private_key", "access_token", "api_key"}
HOSTS = {"github": "github.com", "gitlab": "gitlab.com"}


def _secrets(value, where="$"):
    errors = []
    if isinstance(value, dict):
        for key, child in value.items():
            if key.lower() in SECRET_KEYS:
                errors.append(f"{where}.{key}: credentials are forbidden")
            errors.extend(_secrets(child, f"{where}.{key}"))
    elif isinstance(value, list):
        for i, child in enumerate(value):
            errors.extend(_secrets(child, f"{where}[{i}]"))
    return errors


def _https_parts(value, expected_host):
    if not isinstance(value, str) or any(c.isspace() for c in value):
        return None
    try:
        u = urlsplit(value)
        if (u.scheme != "https" or u.hostname != expected_host or u.username
                or u.password or u.port not in (None, 443) or u.query or u.fragment):
            return None
        if not u.path.startswith("/") or "//" in u.path or "\\\\" in u.path:
            return None
        parts = u.path.strip("/").split("/")
        if not parts or any(not p or p in {".", ".."} or not SAFE_SEGMENT.fullmatch(p) for p in parts):
            return None
        return parts
    except ValueError:
        return None


def validate_evidence(doc):
    errors = _secrets(doc)
    if not isinstance(doc, dict):
        return errors + ["evidence root must be an object"]
    provider = doc.get("provider")
    if provider not in HOSTS:
        return errors + ["provider must be github or gitlab"]
    host = HOSTS[provider]
    repo = _https_parts(doc.get("repository_url"), host)
    archive = _https_parts(doc.get("archive_url"), host)
    if repo is None:
        errors.append(f"repository_url must be a canonical HTTPS {host} project URL")
    elif provider == "github" and len(repo) != 2:
        errors.append("GitHub repository_url must identify exactly owner/repository")
    elif provider == "gitlab" and len(repo) < 2:
        errors.append("GitLab repository_url must identify namespace/project")
    ref = doc.get("observed_ref")
    if not isinstance(ref, str) or not ref.strip() or ref.startswith("-"):
        errors.append("observed_ref must be a non-empty observed ref name")
    commit = doc.get("commit")
    if not isinstance(commit, str) or not COMMIT.fullmatch(commit):
        errors.append("commit must be a full 40- or 64-character lowercase object ID")
    if doc.get("resolved_commit") != commit:
        errors.append("resolved_commit must exactly match commit")
    if doc.get("archive_commit") != commit:
        errors.append("archive_commit must exactly match commit")
    if archive is None or repo is None or not isinstance(commit, str) or not COMMIT.fullmatch(commit):
        errors.append(f"archive_url must be a canonical {host} archive URL")
    elif provider == "github":
        expected = repo + ["archive", commit + ".tar.gz"]
        if archive != expected:
            errors.append("GitHub archive_url must be the repository archive for the exact commit")
    else:
        expected = repo + ["-", "archive", commit, repo[-1] + "-" + commit + ".tar.gz"]
        if archive != expected:
            errors.append("GitLab archive_url must be the project archive for the exact commit")
    fetched_at = doc.get("observed_at")
    try:
        parsed = datetime.fromisoformat(fetched_at.replace("Z", "+00:00")) if isinstance(fetched_at, str) else None
        if parsed is None or parsed.tzinfo is None:
            raise ValueError
    except ValueError:
        errors.append("observed_at must be an offset-aware ISO-8601 timestamp")
    if doc.get("metadata_source") not in {"provider_api", "provider_cli_record"}:
        errors.append("metadata_source must identify provider_api or provider_cli_record")
    return errors


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("evidence", help="JSON provider evidence document")
    args = parser.parse_args()
    try:
        doc = json.loads(open(args.evidence, encoding="utf-8").read())
    except (OSError, json.JSONDecodeError) as exc:
        print(f"provider-evidence: cannot read evidence: {exc}", file=sys.stderr)
        return 2
    errors = validate_evidence(doc)
    if errors:
        print(f"provider-evidence: rejected ({len(errors)} error(s))", file=sys.stderr)
        for error in errors:
            print(" - " + error, file=sys.stderr)
        return 1
    print(json.dumps({
        "schema_version": "1.0",
        "engine": "read-only-provider-evidence-validation",
        "provider": doc["provider"],
        "repository_url": doc["repository_url"],
        "observed_ref": doc["observed_ref"],
        "commit": doc["commit"],
        "archive_url": doc["archive_url"],
        "observed_at": doc["observed_at"],
        "identity_and_commit_metadata_consistent": True,
        "network_accessed": False,
        "credentials_accessed": False,
        "archive_downloaded": False,
        "source_executed": False,
        "repository_writes_enabled": False,
        "status": "metadata_evidence_validated",
    }, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
