#!/usr/bin/env python3
"""Verify a locally supplied source archive against a source lock and provider evidence.

This is an offline, read-only verification stage. It does not fetch archives,
access credentials, extract files, execute source, or mutate repositories.
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import os
import stat
import sys
from pathlib import Path
from urllib.parse import urlsplit


ROOT = Path(__file__).resolve().parent


def load_module(name: str, filename: str):
    spec = importlib.util.spec_from_file_location(name, ROOT / filename)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"cannot load validator module: {filename}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def canonical_project_url(value: str) -> str | None:
    if not isinstance(value, str) or any(c.isspace() for c in value):
        return None
    try:
        parsed = urlsplit(value)
        if (parsed.scheme != "https" or not parsed.hostname or parsed.username
                or parsed.password or parsed.port not in (None, 443)
                or parsed.query or parsed.fragment or not parsed.path.startswith("/")):
            return None
        path = parsed.path.rstrip("/")
        if path.endswith(".git"):
            path = path[:-4]
        if not path or "//" in path or any(p in {"", ".", ".."} for p in path.split("/")[1:]):
            return None
        return f"https://{parsed.hostname.lower()}{path}"
    except ValueError:
        return None


def verify(lock: dict, evidence: dict, source_id: str, archive: str,
           strip_root: bool, max_files: int, max_bytes: int) -> dict:
    pipeline = load_module("fsa_source_pipeline", "source-pipeline.py")
    provider = load_module("fsa_provider_evidence", "provider-evidence.py")
    digest_module = load_module("fsa_source_archive_digest", "source-archive-digest.py")

    lock_errors = pipeline.validate_lock(lock)
    if lock_errors:
        raise ValueError("source lock rejected: " + "; ".join(lock_errors))
    evidence_errors = provider.validate_evidence(evidence)
    if evidence_errors:
        raise ValueError("provider evidence rejected: " + "; ".join(evidence_errors))

    matches = [item for item in lock["sources"] if item["source_id"] == source_id]
    if len(matches) != 1:
        raise ValueError(f"source_id must resolve to exactly one locked source: {source_id}")
    source = matches[0]

    locked_url = canonical_project_url(source["url"])
    evidence_url = canonical_project_url(evidence["repository_url"])
    if locked_url is None or evidence_url is None or locked_url != evidence_url:
        raise ValueError("provider evidence repository does not match the locked source URL")
    if evidence["observed_ref"] != source["ref"]:
        raise ValueError("provider evidence observed_ref does not match the locked source ref")
    if evidence["commit"] != source["commit"]:
        raise ValueError("provider evidence commit does not match the locked source commit")
    if evidence["resolved_commit"] != source["commit"] or evidence["archive_commit"] != source["commit"]:
        raise ValueError("resolved/archive commit evidence does not match the locked source commit")

    archive_path = Path(archive)
    try:
        mode = archive_path.lstat().st_mode
    except OSError as exc:
        raise ValueError(f"cannot inspect local archive: {exc}") from exc
    if not stat.S_ISREG(mode):
        raise ValueError("archive input must be a regular local file, not a symlink or special file")

    actual = digest_module.snapshot_digest(str(archive_path), strip_root, max_files, max_bytes)
    expected = source["source_digest"]
    if actual["digest"] != expected:
        raise ValueError("local archive snapshot digest does not match the source lock")

    return {
        "schema_version": "1.0",
        "engine": "fsa-local-source-archive-verification",
        "status": "local_archive_verified_against_lock_and_metadata",
        "source_id": source_id,
        "lock_id": lock["lock_id"],
        "repository_url": evidence["repository_url"],
        "observed_ref": evidence["observed_ref"],
        "commit": source["commit"],
        "provider": evidence["provider"],
        "archive_url": evidence["archive_url"],
        "observed_at": evidence["observed_at"],
        "normalization": actual["normalization"],
        "expected_digest": expected,
        "actual_digest": actual["digest"],
        "regular_files": actual["regular_files"],
        "uncompressed_bytes": actual["uncompressed_bytes"],
        "lock_identity_matches_evidence": True,
        "archive_digest_matches_lock": True,
        "network_accessed": False,
        "credentials_accessed": False,
        "archive_downloaded": False,
        "archive_extracted": False,
        "source_executed": False,
        "repository_writes_enabled": False,
        "mirror_propagation_enabled": False,
        "provenance_authentication_established": False,
        "license_approval_established": False,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("lock", help="source lock JSON")
    parser.add_argument("evidence", help="provider evidence JSON")
    parser.add_argument("archive", help="already acquired local .tar.gz archive")
    parser.add_argument("--source-id", required=True, help="source ID in the lock")
    parser.add_argument("--strip-root", action="store_true")
    parser.add_argument("--max-files", type=int, default=digest_default_files())
    parser.add_argument("--max-bytes", type=int, default=digest_default_bytes())
    args = parser.parse_args()
    try:
        lock = json.loads(Path(args.lock).read_text(encoding="utf-8"))
        evidence = json.loads(Path(args.evidence).read_text(encoding="utf-8"))
        result = verify(lock, evidence, args.source_id, args.archive,
                        args.strip_root, args.max_files, args.max_bytes)
    except (OSError, json.JSONDecodeError, ValueError, RuntimeError) as exc:
        print(f"source-archive-verification: rejected ({exc})", file=sys.stderr)
        return 1
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0


def digest_default_files() -> int:
    module = load_module("fsa_digest_defaults", "source-archive-digest.py")
    return module.DEFAULT_MAX_FILES


def digest_default_bytes() -> int:
    module = load_module("fsa_digest_defaults_bytes", "source-archive-digest.py")
    return module.DEFAULT_MAX_BYTES


if __name__ == "__main__":
    raise SystemExit(main())
