#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Offline-first reconciliation gate for xnulinux multi-repository evidence."""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

REPOSITORIES = ("xnulinux", "bdfs", "kport")
QUALIFIED_FOR_BUILD = {"buildable", "boot-tested", "runtime-qualified"}
SHA40 = re.compile(r"^[0-9a-f]{40}$")
SHA256 = re.compile(r"^[0-9a-f]{64}$")


def reconcile(manifest: dict) -> list[str]:
    errors: list[str] = []
    if not isinstance(manifest.get("operation_id"), str) or not manifest["operation_id"].strip():
        errors.append("operation_id is required")
    repos = manifest.get("repositories")
    if not isinstance(repos, dict):
        return errors + ["repositories object is required"]

    for name in REPOSITORIES:
        record = repos.get(name)
        if not isinstance(record, dict):
            errors.append(f"missing repository evidence: {name}")
            continue
        if not SHA40.fullmatch(str(record.get("commit", ""))):
            errors.append(f"{name}: commit must be a full 40-character Git SHA")
        checks = record.get("checks")
        if not isinstance(checks, list) or not checks:
            errors.append(f"{name}: at least one required check is required")
        elif any(not isinstance(check, dict) or check.get("conclusion") != "success" for check in checks):
            errors.append(f"{name}: every required check must conclude success")

    xnulinux = repos.get("xnulinux", {})
    bdfs = repos.get("bdfs", {})
    kport = repos.get("kport", {})
    source_revision = xnulinux.get("commit") if isinstance(xnulinux, dict) else None
    if isinstance(bdfs, dict):
        profile = bdfs.get("profile")
        if not isinstance(profile, dict):
            errors.append("bdfs: capability profile evidence is required")
        else:
            if profile.get("schema_version") != "1.0.0":
                errors.append("bdfs: unsupported capability schema version")
            if profile.get("source_revision") != source_revision:
                errors.append("bdfs: profile source_revision does not match xnulinux commit")
            if profile.get("qualification_state") not in QUALIFIED_FOR_BUILD:
                errors.append("bdfs: profile is not build-qualified")
            if not SHA256.fullmatch(str(profile.get("profile_digest", ""))):
                errors.append("bdfs: profile_digest must be a SHA-256 digest")
    if isinstance(kport, dict) and isinstance(bdfs, dict):
        artifact = kport.get("artifact")
        profile = bdfs.get("profile")
        if not isinstance(artifact, dict):
            errors.append("kport: artifact evidence is required")
        elif isinstance(profile, dict):
            if artifact.get("source_revision") != source_revision:
                errors.append("kport: artifact source_revision does not match xnulinux commit")
            if artifact.get("profile_digest") != profile.get("profile_digest"):
                errors.append("kport: artifact was not built against the reconciled BDFS profile")
            if artifact.get("kernel_release") != profile.get("kernel_release"):
                errors.append("kport: artifact kernel_release does not match BDFS profile")
            if not SHA256.fullmatch(str(artifact.get("artifact_digest", ""))):
                errors.append("kport: artifact_digest must be a SHA-256 digest")
    return errors


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, required=True, help="evidence snapshot JSON")
    args = parser.parse_args()
    try:
        manifest = json.loads(args.manifest.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        print(f"[fsa-xnulinux][blocked] cannot read manifest: {exc}", file=sys.stderr)
        return 2
    failures = reconcile(manifest)
    if failures:
        for failure in failures:
            print(f"[fsa-xnulinux][blocked] {failure}", file=sys.stderr)
        return 1
    print("[fsa-xnulinux] repository, profile, checks and artifact evidence reconcile")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
