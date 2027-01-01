#!/usr/bin/env python3
"""Offline validation of provider archive acquisition execution contracts.

This validates exact repository/commit/archive URL binding. It never connects
to a provider, reads credentials, downloads or extracts archives, or executes
source code.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from urllib.parse import urlsplit

COMMIT = re.compile(r"^(?:[0-9a-f]{40}|[0-9a-f]{64})$")
ORIGINS = {"github": "https://api.github.com", "gitlab": "https://gitlab.com"}


def canonical_https(value: object, host: str) -> tuple[str, ...] | None:
    if not isinstance(value, str) or not value or any(c.isspace() for c in value):
        return None
    try:
        parsed = urlsplit(value)
        if (parsed.scheme != "https" or parsed.hostname != host
                or parsed.username is not None or parsed.password is not None
                or parsed.port not in (None, 443) or parsed.query or parsed.fragment
                or parsed.path.endswith("/") or "%" in parsed.path
                or "\\" in parsed.path or "//" in parsed.path):
            return None
        parts = parsed.path.lstrip("/").split("/")
        if len(parts) < 2 or any(not p or p in {".", ".."} for p in parts):
            return None
        return tuple(parts)
    except (TypeError, ValueError):
        return None


def validate(contract: object) -> list[str]:
    if not isinstance(contract, dict):
        return ["contract root must be an object"]
    errors: list[str] = []
    provider = contract.get("provider")
    if provider not in ORIGINS:
        return ["provider must be github or gitlab"]
    host = "github.com" if provider == "github" else "gitlab.com"
    repo = canonical_https(contract.get("repository_url"), host)
    if repo is None:
        errors.append("repository_url must be a canonical HTTPS provider project URL")
    commit = contract.get("expected_commit")
    if not isinstance(commit, str) or not COMMIT.fullmatch(commit):
        errors.append("expected_commit must be a full lowercase 40- or 64-character object ID")
    if contract.get("provider_origin") != ORIGINS[provider]:
        errors.append("provider_origin does not match the selected provider")
    if contract.get("redirect_policy") != "same_origin_only":
        errors.append("redirect_policy must be same_origin_only")
    if contract.get("credential_mode") != "anonymous_read_only":
        errors.append("credential_mode must be anonymous_read_only")
    for field in ("extraction_enabled", "source_execution_enabled",
                  "repository_writes_enabled", "mirror_propagation_enabled"):
        if contract.get(field) is not False:
            errors.append(f"{field} must be false")
    timeout = contract.get("request_timeout_seconds")
    if not isinstance(timeout, int) or isinstance(timeout, bool) or not 1 <= timeout <= 120:
        errors.append("request_timeout_seconds must be an integer from 1 through 120")
    maximum = contract.get("maximum_response_bytes")
    if not isinstance(maximum, int) or isinstance(maximum, bool) or not 1 <= maximum <= 1073741824:
        errors.append("maximum_response_bytes must be an integer from 1 through 1073741824")

    archive = contract.get("archive_url")
    archive_parts = canonical_https(archive, host)
    if archive_parts is None:
        errors.append("archive_url must be a canonical HTTPS URL on the selected provider host")
    elif repo is not None and isinstance(commit, str) and COMMIT.fullmatch(commit):
        if provider == "github":
            expected = (*repo, "archive", commit + ".tar.gz")
        else:
            project = repo[-1]
            expected = (*repo, "-", "archive", commit, project + "-" + commit + ".tar.gz")
        if archive_parts != expected:
            errors.append("archive_url path must bind exactly to repository path and expected_commit")
    return errors


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("contract", help="provider acquisition execution contract JSON")
    args = parser.parse_args()
    try:
        document = json.loads(Path(args.contract).read_text(encoding="utf-8"))
        errors = validate(document)
    except (OSError, json.JSONDecodeError) as exc:
        print(f"provider-acquisition-execution: cannot read contract ({exc})", file=sys.stderr)
        return 2
    if errors:
        print(f"provider-acquisition-execution: rejected ({len(errors)} error(s))", file=sys.stderr)
        for error in errors:
            print(f" - {error}", file=sys.stderr)
        return 1
    print(json.dumps({
        "schema_version": "1.0",
        "engine": "fsa-provider-acquisition-execution-contract-validation",
        "status": "contract_consistent_offline",
        "provider": document["provider"],
        "repository_url": document["repository_url"],
        "expected_commit": document["expected_commit"],
        "archive_url_repository_commit_binding": True,
        "network_accessed": False,
        "credentials_accessed": False,
        "archive_downloaded": False,
        "archive_extracted": False,
        "source_executed": False,
        "repository_writes_enabled": False,
        "mirror_propagation_enabled": False,
        "provenance_authenticated": False
    }, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
