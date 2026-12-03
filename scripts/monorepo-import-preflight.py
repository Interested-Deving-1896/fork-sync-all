#!/usr/bin/env python3
"""Build a deterministic, side-effect-free plan from a pinned import manifest."""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import PurePosixPath
from urllib.parse import urlparse


def fail(message: str) -> None:
    raise ValueError(message)


def validate_manifest(data: object) -> dict:
    if not isinstance(data, dict):
        fail("manifest root must be an object")
    if set(data) != {"schema_version", "destination", "sources"}:
        fail("manifest contains unknown or missing top-level fields; expected schema_version, destination, and sources")
    if data["schema_version"] != "1.0":
        fail("unsupported schema_version; expected 1.0")

    destination = data["destination"]
    if not isinstance(destination, dict):
        fail("destination must be an object")
    allowed_destination = {"owner", "name", "branch", "private", "expected_state"}
    if set(destination) - allowed_destination or not {"owner", "name", "branch", "private"} <= set(destination):
        fail("destination has missing or unknown fields")
    owner, name, branch = destination["owner"], destination["name"], destination["branch"]
    if not isinstance(owner, str) or not re.fullmatch(r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,37}[A-Za-z0-9])?", owner):
        fail("destination.owner is not a valid GitHub owner identifier")
    if not isinstance(name, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,99}", name):
        fail("destination.name is not a valid repository name")
    if not isinstance(branch, str) or not branch or len(branch) > 255 or branch.startswith("-") or any(c in branch for c in " ~^:?*[\\"):
        fail("destination.branch is not a safe Git ref")
    if branch.endswith("/") or branch.endswith(".") or "//" in branch or ".." in branch or "@{" in branch:
        fail("destination.branch is not a safe Git ref")
    if not isinstance(destination["private"], bool):
        fail("destination.private must be boolean")
    expected_state = destination.get("expected_state", "unknown")
    if not isinstance(expected_state, str) or expected_state not in {"unknown", "absent", "existing"}:
        fail("destination.expected_state must be unknown, absent, or existing")

    sources = data["sources"]
    if not isinstance(sources, list) or not sources:
        fail("sources must be a non-empty array")
    seen_ids, seen_paths = set(), set()
    normalized = []
    for index, source in enumerate(sources):
        prefix = f"sources[{index}]"
        if not isinstance(source, dict):
            fail(f"{prefix} must be an object")
        required = {"id", "url", "ref", "commit_sha", "path", "license_evidence"}
        if set(source) != required:
            fail(f"{prefix} must contain exactly {', '.join(sorted(required))}")
        source_id = source["id"]
        if not isinstance(source_id, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}", source_id):
            fail(f"{prefix}.id is invalid")
        if source_id in seen_ids:
            fail(f"duplicate source id: {source_id}")
        seen_ids.add(source_id)

        url = source["url"]
        parsed = urlparse(url) if isinstance(url, str) else None
        if not parsed or parsed.scheme not in {"https", "ssh", "git"} or not parsed.netloc:
            fail(f"{prefix}.url must be an absolute https, ssh, or git URL")
        if parsed.username or parsed.password:
            fail(f"{prefix}.url must not embed credentials")
        if not isinstance(source["ref"], str) or not source["ref"].strip():
            fail(f"{prefix}.ref must be a non-empty selected ref")
        commit = source["commit_sha"]
        if not isinstance(commit, str) or not re.fullmatch(r"(?:[0-9a-fA-F]{40}|[0-9a-fA-F]{64})", commit):
            fail(f"{prefix}.commit_sha must be a full 40- or 64-character hexadecimal object id")

        path = source["path"]
        if not isinstance(path, str) or not path or path.startswith("/") or "\\" in path:
            fail(f"{prefix}.path must be a relative POSIX path")
        normalized_path = PurePosixPath(path).as_posix()
        parts = normalized_path.split("/")
        if normalized_path != path or any(part in {"", ".", ".."} for part in parts):
            fail(f"{prefix}.path contains an unsafe path component")
        if any(path == previous or path.startswith(previous + "/") or previous.startswith(path + "/") for previous in seen_paths):
            fail(f"destination path collision: {path}")
        seen_paths.add(path)

        evidence = source["license_evidence"]
        if not isinstance(evidence, dict) or set(evidence) - {"spdx_expression", "evidence_url", "review_status", "review_note"}:
            fail(f"{prefix}.license_evidence has unknown fields")
        if not {"spdx_expression", "evidence_url", "review_status"} <= set(evidence):
            fail(f"{prefix}.license_evidence is incomplete")
        if not isinstance(evidence["spdx_expression"], str) or not evidence["spdx_expression"].strip():
            fail(f"{prefix}.license_evidence.spdx_expression is required (use NOASSERTION when unknown)")
        evidence_url = evidence["evidence_url"]
        evidence_parsed = urlparse(evidence_url) if isinstance(evidence_url, str) else None
        if not evidence_parsed or evidence_parsed.scheme not in {"https", "http"} or not evidence_parsed.netloc:
            fail(f"{prefix}.license_evidence.evidence_url must be an absolute HTTP(S) URL")
        status = evidence["review_status"]
        if not isinstance(status, str) or status not in {"pending", "approved", "blocked"}:
            fail(f"{prefix}.license_evidence.review_status is invalid")
        normalized.append({
            "id": source_id,
            "url": url,
            "ref": source["ref"],
            "commit_sha": commit.lower(),
            "path": path,
            "license_evidence": evidence,
        })

    return {
        "schema_version": "1.0",
        "destination": {
            "owner": owner,
            "name": name,
            "branch": branch,
            "private": destination["private"],
            "expected_state": expected_state,
        },
        "sources": normalized,
    }


def build_plan(manifest: dict) -> dict:
    license_blockers = [
        source["id"] for source in manifest["sources"]
        if source["license_evidence"]["review_status"] != "approved"
    ]
    canonical = json.dumps(manifest, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    digest = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
    return {
        "plan_version": "1.0",
        "plan_sha256": digest,
        "status": "blocked" if license_blockers else "planned",
        "execution_eligible": False,
        "execution_eligibility_reason": (
            "Preflight is read-only and does not authorize execution; provider identity, permissions, "
            "remote refs, destination state, and #1011 authorization must be checked separately."
        ),
        "checks": {
            "manifest_structure": "passed",
            "immutable_source_commits": "pinned",
            "destination_paths": "unique",
            "license_review": "blocked" if license_blockers else "approved",
            "remote_refs": "not_checked",
            "destination_state": "not_checked",
            "provider_permissions": "not_checked",
            "global_authorization": "not_requested",
        },
        "license_blockers": license_blockers,
        "destination": manifest["destination"],
        "sources": manifest["sources"],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", required=True, help="path to a version 1.0 JSON import manifest")
    parser.add_argument("--output", help="optional path for the JSON plan; stdout is used by default")
    args = parser.parse_args()
    try:
        with open(args.manifest, encoding="utf-8") as stream:
            manifest = validate_manifest(json.load(stream))
        plan = build_plan(manifest)
        rendered = json.dumps(plan, indent=2, sort_keys=True) + "\n"
        if args.output:
            with open(args.output, "w", encoding="utf-8") as stream:
                stream.write(rendered)
        else:
            sys.stdout.write(rendered)
        return 0
    except (OSError, json.JSONDecodeError, ValueError) as exc:
        print(f"monorepo-import-preflight: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
