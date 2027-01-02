#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Collect exact-head GitHub evidence and emit bounded Claim Calibration inputs."""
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
from datetime import datetime, timedelta, timezone
from pathlib import Path

API_ROOT = "https://api.github.com"
LOGICAL_REPOS = ("xnulinux", "bdfs", "kport")
SHA40 = re.compile(r"^[0-9a-f]{40}$")
FRESHNESS_MAX_AGE = timedelta(hours=24)
CHECK_POLICY_VERSION = "xnulinux-required-checks/v1"
ARTIFACT_POLICY_VERSION = "xnulinux-source-bundle/v1"
COLLECTOR_VERSION = "xnulinux-evidence-collector/1"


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


def _timestamp(value: object, label: str) -> datetime:
    if not isinstance(value, str) or not value.strip():
        raise EvidenceError(f"{label}: completion timestamp is missing")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise EvidenceError(f"{label}: completion timestamp is invalid") from exc
    if parsed.tzinfo is None:
        raise EvidenceError(f"{label}: completion timestamp must include a timezone")
    return parsed.astimezone(timezone.utc)


def _is_fresh(observed_at: datetime, now: datetime) -> bool:
    age = now - observed_at
    return timedelta(0) <= age <= FRESHNESS_MAX_AGE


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
    now: datetime | None = None,
) -> dict:
    now = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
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
        if not SHA40.fullmatch(sha):
            raise EvidenceError(f"{name}: commit must be a full lowercase 40-character Git SHA")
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
    claims: list[dict] = []
    evidence: list[dict] = []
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
            check_id = successful.get("id")
            if not isinstance(check_id, int) or check_id <= 0:
                raise EvidenceError(f"{name}: required check {required_name!r} has no valid check-run ID")
            observed = _timestamp(successful.get("completed_at"), f"{name}/{required_name}")
            app = successful.get("app") or {}
            app_slug = app.get("slug") if isinstance(app, dict) else None
            if not isinstance(app_slug, str) or not app_slug.strip():
                raise EvidenceError(f"{name}: required check {required_name!r} has no verifier app identity")
            scope = f"repo:{repository}@{sha}"
            evidence_id = f"github-check-run:{repository}:{check_id}"
            selected.append({
                "id": check_id,
                "name": required_name,
                "status": successful["status"],
                "conclusion": successful["conclusion"],
                "head_sha": successful["head_sha"],
                "completed_at": successful["completed_at"],
                "app_slug": app_slug,
            })
            evidence.append({
                "evidence_id": evidence_id,
                "scope": scope,
                "state": "completed",
                "verification": "verified",
                "fresh": _is_fresh(observed, now),
                "coverage": "complete",
                "source_id": f"github:{repository}:check-run:{check_id}",
                "source_revision": sha,
                "observed_at": observed.isoformat().replace("+00:00", "Z"),
                "verifier": f"github-check-runs-api/{app_slug}",
                "policy_version": CHECK_POLICY_VERSION,
            })
            claims.append({
                "claim_id": f"required-check:{repository}:{check_id}",
                "text": f"Required check {required_name!r} completed successfully for {repository}@{sha}.",
                "scope": scope,
                "kind": "completed",
                "asserted_state": "completed",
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
    run_id = run.get("id")
    if not isinstance(run_id, int) or run_id != kport_run_id:
        raise EvidenceError("KPort source-bundle run has no matching numeric run ID")
    run_observed = _timestamp(run.get("completed_at"), "KPort source-bundle run")
    artifact_scope = f"artifact:{kport_repository}:run:{kport_run_id}"
    evidence.append({
        "evidence_id": f"github-workflow-run:{kport_repository}:{kport_run_id}:artifact:{artifact_digest}",
        "scope": artifact_scope,
        "state": "verified",
        "verification": "verified",
        "fresh": _is_fresh(run_observed, now),
        "coverage": "complete",
        "source_id": f"github:{kport_repository}:workflow-run:{kport_run_id}",
        "source_revision": kport_commit,
        "artifact_source_revision": provenance["source_revision"],
        "artifact_digest": artifact_digest,
        "profile_digest": profile_digest,
        "observed_at": run_observed.isoformat().replace("+00:00", "Z"),
        "verifier": f"{COLLECTOR_VERSION}/artifact-provenance",
        "policy_version": ARTIFACT_POLICY_VERSION,
    })
    claims.append({
        "claim_id": f"source-bundle-artifact:{kport_repository}:{kport_run_id}",
        "text": (
            f"KPort run {kport_run_id} produced a source bundle whose provenance matches "
            f"xnulinux commit {xnulinux_commit}, BDFS profile {profile_digest}, and kernel {expected_kernel}."
        ),
        "scope": artifact_scope,
        "kind": "verified",
        "asserted_state": "verified",
    })

    records["bdfs"]["profile"] = {
        "profile_json": profile_raw,
        "profile_digest": profile_digest,
    }
    records["kport"]["artifact"] = {
        "source_revision": provenance["source_revision"],
        "profile_digest": provenance["profile_sha256"],
        "kernel_release": provenance["kernel_release"],
        "artifact_digest": artifact_digest,
        "workflow_run_id": kport_run_id,
        "completed_at": run_observed.isoformat().replace("+00:00", "Z"),
    }
    return {
        "operation_id": operation_id,
        "repositories": records,
        "claims": claims,
        "evidence": evidence,
        "claim_calibration_policy": {
            "collector_version": COLLECTOR_VERSION,
            "check_policy_version": CHECK_POLICY_VERSION,
            "artifact_policy_version": ARTIFACT_POLICY_VERSION,
            "freshness_max_age_seconds": int(FRESHNESS_MAX_AGE.total_seconds()),
            "evaluation_time": now.isoformat().replace("+00:00", "Z"),
        },
    }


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
