#!/usr/bin/env python3
"""Validate an Akamai/Linode import manifest without network or provider access.

The validator is deliberately stdlib-only. It never clones repositories, resolves
refs, contacts APIs, reads credentials, writes provider state, or authorizes import.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path
from urllib.parse import urlsplit

SHA40 = re.compile(r"^[0-9a-f]{40}$")
NAME = re.compile(r"^[A-Za-z0-9_.-]+$")
OWNER = re.compile(r"^[A-Za-z0-9-]+$")
ALLOWED_OWNERS = {"akamai-developers", "linode"}


def fail(errors: list[str], message: str) -> None:
    errors.append(message)


def safe_https_url(value: object) -> bool:
    if not isinstance(value, str):
        return False
    try:
        parsed = urlsplit(value)
        return (
            parsed.scheme == "https"
            and bool(parsed.hostname)
            and parsed.username is None
            and parsed.password is None
            and not parsed.fragment
        )
    except ValueError:
        return False


def validate(data: object) -> list[str]:
    errors: list[str] = []
    if not isinstance(data, dict):
        return ["manifest must be a JSON object"]

    allowed_top = {"schema_version", "scope", "repositories"}
    extra = set(data) - allowed_top
    if extra:
        fail(errors, f"unexpected top-level keys: {', '.join(sorted(extra))}")
    if data.get("schema_version") != "1.0.0":
        fail(errors, "schema_version must be '1.0.0'")

    scope = data.get("scope")
    if not isinstance(scope, dict):
        fail(errors, "scope must be an object")
        scope = {}
    if set(scope) != {"source_organizations", "destination_owner", "purpose"}:
        fail(errors, "scope must contain only source_organizations, destination_owner, purpose")
    owners = scope.get("source_organizations")
    if (not isinstance(owners, list) or not owners
            or any(not isinstance(owner, str) or owner not in ALLOWED_OWNERS for owner in owners)
            or len({owner for owner in owners if isinstance(owner, str)}) != len(owners)):
        fail(errors, "scope.source_organizations must be a non-empty unique list of allowed organizations")
    if not isinstance(scope.get("destination_owner"), str) or not OWNER.fullmatch(scope["destination_owner"]):
        fail(errors, "scope.destination_owner is invalid")
    if not isinstance(scope.get("purpose"), str) or not scope["purpose"].strip() or len(scope["purpose"]) > 500:
        fail(errors, "scope.purpose must contain 1..500 characters")

    repos = data.get("repositories")
    if not isinstance(repos, list):
        fail(errors, "repositories must be an array")
        return errors
    seen_sources: set[tuple[str, str]] = set()
    seen_destinations: set[tuple[str, str]] = set()
    required = {
        "source_platform", "source_owner", "source_repo", "source_default_branch",
        "source_commit_sha", "source_visibility", "archived", "fork", "license_spdx",
        "license_evidence_url", "provenance_url", "source_size_kb", "lfs_present",
        "submodules_present", "include_branches", "include_tags", "destination_owner",
        "destination_repo", "collision_check", "allowlist_status"
    }
    optional = {"review_notes"}
    for index, item in enumerate(repos):
        prefix = f"repositories[{index}]"
        if not isinstance(item, dict):
            fail(errors, f"{prefix} must be an object")
            continue
        missing = required - set(item)
        extra = set(item) - required - optional
        if missing:
            fail(errors, f"{prefix} missing keys: {', '.join(sorted(missing))}")
        if extra:
            fail(errors, f"{prefix} has unexpected keys: {', '.join(sorted(extra))}")
        if item.get("source_platform") != "github":
            fail(errors, f"{prefix}.source_platform must be github")
        owner = item.get("source_owner")
        if not isinstance(owner, str) or owner not in ALLOWED_OWNERS:
            fail(errors, f"{prefix}.source_owner is not an allowed source organization")
        if isinstance(owners, list) and owner not in owners:
            fail(errors, f"{prefix}.source_owner is outside the declared scope")
        repo = item.get("source_repo")
        if not isinstance(repo, str) or not NAME.fullmatch(repo):
            fail(errors, f"{prefix}.source_repo is invalid")
        branch = item.get("source_default_branch")
        if not isinstance(branch, str) or not branch.strip() or len(branch) > 255:
            fail(errors, f"{prefix}.source_default_branch is invalid")
        if not isinstance(item.get("source_commit_sha"), str) or not SHA40.fullmatch(item["source_commit_sha"]):
            fail(errors, f"{prefix}.source_commit_sha must be a full 40-character lowercase SHA")
        if not isinstance(item.get("source_visibility"), str) or item.get("source_visibility") not in {"public", "private", "internal", "unknown"}:
            fail(errors, f"{prefix}.source_visibility is invalid")
        for key in ("archived", "fork", "lfs_present", "submodules_present", "include_branches", "include_tags"):
            if not isinstance(item.get(key), bool):
                fail(errors, f"{prefix}.{key} must be boolean")
        license_id = item.get("license_spdx")
        if not isinstance(license_id, str) or not license_id.strip() or len(license_id) > 100:
            fail(errors, f"{prefix}.license_spdx must identify a reviewed license or use NOASSERTION")
        for key in ("license_evidence_url", "provenance_url"):
            if not safe_https_url(item.get(key)):
                fail(errors, f"{prefix}.{key} must be an HTTPS URL without embedded credentials or fragment")
        size = item.get("source_size_kb")
        if isinstance(size, bool) or not isinstance(size, int) or size < 0:
            fail(errors, f"{prefix}.source_size_kb must be a non-negative integer (GitHub API KiB)")
        dest_owner = item.get("destination_owner")
        dest_repo = item.get("destination_repo")
        if not isinstance(dest_owner, str) or not OWNER.fullmatch(dest_owner):
            fail(errors, f"{prefix}.destination_owner is invalid")
        if not isinstance(dest_repo, str) or not NAME.fullmatch(dest_repo):
            fail(errors, f"{prefix}.destination_repo is invalid")
        if dest_owner != scope.get("destination_owner"):
            fail(errors, f"{prefix}.destination_owner differs from scope.destination_owner")
        if not isinstance(item.get("collision_check"), str) or item.get("collision_check") not in {"not_checked", "clear", "collision"}:
            fail(errors, f"{prefix}.collision_check is invalid")
        if not isinstance(item.get("allowlist_status"), str) or item.get("allowlist_status") not in {"not_reviewed", "approved", "rejected"}:
            fail(errors, f"{prefix}.allowlist_status is invalid")
        source_key = (str(owner), str(repo).lower())
        dest_key = (str(dest_owner).lower(), str(dest_repo).lower())
        if source_key in seen_sources:
            fail(errors, f"{prefix} duplicates a source repository")
        if dest_key in seen_destinations:
            fail(errors, f"{prefix} duplicates a destination repository")
        seen_sources.add(source_key)
        seen_destinations.add(dest_key)
        if item.get("archived") is True:
            fail(errors, f"{prefix} is archived and requires explicit separate policy review")
        if item.get("source_visibility") != "public":
            fail(errors, f"{prefix} is not confirmed public")
        if isinstance(item.get("license_spdx"), str) and item.get("license_spdx") in {"NOASSERTION", "NONE", "UNLICENSED"}:
            fail(errors, f"{prefix} does not have an import-cleared license")
        if item.get("collision_check") != "clear":
            fail(errors, f"{prefix} destination collision check is not clear")
        if item.get("allowlist_status") != "approved":
            fail(errors, f"{prefix} is not on the reviewed per-repository allowlist")
    if not repos:
        fail(errors, "repositories is empty; no candidate has been inventoried")
    return errors


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    args = parser.parse_args()
    try:
        raw = args.manifest.read_bytes()
        data = json.loads(raw)
    except OSError as exc:
        print(f"ERROR: cannot read manifest: {exc}", file=sys.stderr)
        return 2
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        print(f"ERROR: invalid JSON: {exc}", file=sys.stderr)
        return 2

    digest = hashlib.sha256(raw).hexdigest()
    errors = validate(data)
    print(f"manifest_sha256={digest}")
    if errors:
        for error in errors:
            print(f"ERROR: {error}", file=sys.stderr)
        print(f"REJECTED: {len(errors)} validation error(s)", file=sys.stderr)
        return 1
    print(f"VALID: {len(data['repositories'])} candidate(s); offline evidence only")
    print("NOT AUTHORIZED: validation does not permit cloning, import, registration, push, dispatch, or provisioning")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
