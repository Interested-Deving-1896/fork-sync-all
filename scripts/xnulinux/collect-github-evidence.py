#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Collect authenticated exact-head GitHub checks and a KPort source artifact into an FSA manifest."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
import tarfile
import urllib.error
import urllib.request
from pathlib import Path

API_ROOT = "https://api.github.com"
LOGICAL_REPOS = ("xnulinux", "bdfs", "kport")
GIT_OBJECT_ID = re.compile(r"^(?:[0-9a-f]{40}|[0-9a-f]{64})$")


class EvidenceError(RuntimeError):
    """Raised when provider evidence is missing, stale or inconsistent."""


def github_api_get(path: str, token: str) -> dict:
    request = urllib.request.Request(
        API_ROOT + path,
        headers={
            "Accept": "application/vnd.github+json",
            "Authorization": f"Bearer {token}",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "FSA-xnulinux-evidence-collector",
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            return json.loads(response.read().decode("utf-8"))
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
        raise EvidenceError(f"GitHub API request failed for {path}: {exc}") from exc


def load_artifact_provenance(artifact_path: Path) -> tuple[dict, str]:
    raw = artifact_path.read_bytes()
    try:
        with tarfile.open(artifact_path, mode="r:gz") as archive:
            member = archive.getmember("xnulinux-build-provenance.json")
            stream = archive.extractfile(member)
            if stream is None:
                raise EvidenceError("source bundle provenance entry is not a regular file")
            provenance = json.loads(stream.read().decode("utf-8"))
    except (OSError, KeyError, tarfile.TarError, json.JSONDecodeError, UnicodeDecodeError) as exc:
        raise EvidenceError(f"cannot read KPort source bundle provenance: {exc}") from exc
    if provenance.get("artifact_type") != "xnulinux-source-bundle":
        raise EvidenceError("KPort artifact is not an xnulinux source bundle")
    return provenance, hashlib.sha256(raw).hexdigest()


def collect_manifest(
    *,
    operation_id: str,
    repositories: dict,
    required_checks: dict,
    xnulinux_commit: str,
    bdfs_commit: str,
    kport_commit: str,
    kport_run_id: int,
    profile_path: Path,
    artifact_path: Path,
    token: str,
    api_get=github_api_get,
) -> dict:
    commits = {
        "xnulinux": xnulinux_commit,
        "bdfs": bdfs_commit,
        "kport": kport_commit,
    }
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,127}", operation_id):
        raise EvidenceError("operation_id must be 1-128 safe identifier characters")
    if not isinstance(repositories, dict) or not isinstance(required_checks, dict):
        raise EvidenceError("repository and required-check policy must be JSON objects")
    if not token:
        raise EvidenceError("a GitHub token is required")
    for name, sha in commits.items():
        if not GIT_OBJECT_ID.fullmatch(sha):
            raise EvidenceError(f"{name}: commit must be a full lowercase SHA-1 or SHA-256 Git object ID")
        if not isinstance(repositories.get(name), str) or "/" not in repositories[name]:
            raise EvidenceError(f"{name}: repository must be owner/name")
        if not isinstance(required_checks.get(name), list) or not required_checks[name]:
            raise EvidenceError(f"{name}: at least one required check name must be configured")

    profile_raw = profile_path.read_text(encoding="utf-8")
    profile_document = json.loads(profile_raw)
    if not isinstance(profile_document, dict):
        raise EvidenceError("BDFS profile JSON must be an object")
    profile_digest = hashlib.sha256(profile_raw.encode("utf-8")).hexdigest()
    xnu_profile = profile_document.get("xnulinux")
    host_profile = profile_document.get("host")
    qualification = profile_document.get("qualification")
    if not isinstance(xnu_profile, dict) or xnu_profile.get("source_revision") != xnulinux_commit:
        raise EvidenceError("BDFS profile source revision does not match the exact xnulinux commit")
    if profile_document.get("schema_version") != "1.0.0":
        raise EvidenceError("unsupported BDFS capability schema version")
    if not isinstance(host_profile, dict) or not isinstance(host_profile.get("kernel_release"), str):
        raise EvidenceError("BDFS profile host.kernel_release is required")
    if not isinstance(qualification, dict) or qualification.get("state") not in {"buildable", "boot-tested", "runtime-qualified"}:
        raise EvidenceError("BDFS profile is not independently build-qualified")

    records = {}
    for name in LOGICAL_REPOS:
        repository = repositories[name]
        sha = commits[name]
        response = api_get(
            f"/repos/{repository}/commits/{sha}/check-runs?per_page=100",
            token,
        )
        available = response.get("check_runs", [])
        selected = []
        for required_name in required_checks[name]:
            matches = [
                check for check in available
                if check.get("name") == required_name and check.get("head_sha") == sha
            ]
            matches.sort(key=lambda check: check.get("created_at", ""), reverse=True)
            latest = matches[0] if matches else None
            successful = (
                latest
                if latest is not None
                and latest.get("status") == "completed"
                and latest.get("conclusion") == "success"
                else None
            )
            if successful is None:
                raise EvidenceError(
                    f"{name}: required check {required_name!r} is missing, pending, failed or bound to another SHA"
                )
            selected.append({
                "name": required_name,
                "status": successful["status"],
                "conclusion": successful["conclusion"],
                "head_sha": successful["head_sha"],
            })
        records[name] = {"commit": sha, "checks": selected}

    kport_repository = repositories["kport"]
    run = api_get(f"/repos/{kport_repository}/actions/runs/{kport_run_id}", token)
    if run.get("head_sha") != kport_commit:
        raise EvidenceError("KPort workflow run head_sha does not match the requested KPort commit")
    if run.get("path") != ".github/workflows/xnulinux-profile-gated-bundle.yml":
        raise EvidenceError("KPort run is not from the profile-gated xnulinux source-bundle workflow")
    if run.get("status") != "completed" or run.get("conclusion") != "success":
        raise EvidenceError("KPort source-bundle workflow run is not completed successfully")

    provenance, artifact_digest = load_artifact_provenance(artifact_path)
    expected_kernel = host_profile["kernel_release"]
    if provenance.get("source_revision") != xnulinux_commit:
        raise EvidenceError("KPort artifact source revision does not match xnulinux commit")
    if provenance.get("profile_sha256") != profile_digest:
        raise EvidenceError("KPort artifact was built against a different BDFS profile digest")
    if provenance.get("kernel_release") != expected_kernel:
        raise EvidenceError("KPort artifact kernel release does not match the BDFS profile")

    records["bdfs"]["profile"] = {
        "profile_json": profile_raw,
        "profile_digest": profile_digest,
    }
    records["kport"]["artifact"] = {
        "source_revision": provenance["source_revision"],
        "profile_digest": provenance["profile_sha256"],
        "kernel_release": provenance["kernel_release"],
        "artifact_digest": artifact_digest,
    }
    return {"operation_id": operation_id, "repositories": records}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--operation-id", required=True)
    parser.add_argument("--config", type=Path, required=True, help="JSON repository and required-check policy")
    parser.add_argument("--xnulinux-commit", required=True)
    parser.add_argument("--bdfs-commit", required=True)
    parser.add_argument("--kport-commit", required=True)
    parser.add_argument("--kport-run-id", type=int, required=True)
    parser.add_argument("--profile-json", type=Path, required=True)
    parser.add_argument("--artifact-bundle", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    token = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN") or ""
    try:
        config = json.loads(args.config.read_text(encoding="utf-8"))
        manifest = collect_manifest(
            operation_id=args.operation_id,
            repositories=config["repositories"],
            required_checks=config["required_checks"],
            xnulinux_commit=args.xnulinux_commit,
            bdfs_commit=args.bdfs_commit,
            kport_commit=args.kport_commit,
            kport_run_id=args.kport_run_id,
            profile_path=args.profile_json,
            artifact_path=args.artifact_bundle,
            token=token,
        )
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    except (OSError, ValueError, KeyError, json.JSONDecodeError, EvidenceError) as exc:
        print(f"[fsa-xnulinux][blocked] {exc}", file=sys.stderr)
        return 1
    print(f"[fsa-xnulinux] authenticated exact-head evidence written to {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
