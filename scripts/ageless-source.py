#!/usr/bin/env python3
"""Offline, fail-closed evaluator for Ageless Linux source-family evidence.

Consumes caller-captured JSON only. No network, checkout, build, package
installation, signature verification, provider write, or OS mutation occurs.
A clean report means structural validation only.
"""
from __future__ import annotations
import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

ENGINE_ID = "ageless-source"
SCHEMA_VERSION = "1.0"
REPOSITORIES = {
    "agelesslinux.org": "https://github.com/Interested-Deving-1896/agelesslinux.org",
    "agelesslinux.github.io": "https://github.com/Interested-Deving-1896/agelesslinux.github.io",
    "agelesslinux": "https://github.com/Interested-Deving-1896/agelesslinux",
    "store.agelesslinux.org": "https://github.com/Interested-Deving-1896/store.agelesslinux.org",
}
SHA = re.compile(r"^[0-9a-f]{40}$")
DIGEST = re.compile(r"^(?:sha256:)?[0-9a-f]{64}$")
SECRET_KEY = re.compile(r"(?:token|password|secret|private.?key|access.?key|api.?key|cookie)", re.I)
PERSONAL_KEY = re.compile(r"^(?:age|birth.?date|date.?of.?birth|dob|identity|user.?id|account.?id|email|phone)$", re.I)
SIGNATURE_STATES = {"missing", "not_checked", "verified", "invalid", "unknown"}


def _nonempty(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _scan_forbidden(value: Any, path: str = "$") -> list[str]:
    errors: list[str] = []
    if isinstance(value, dict):
        for key, child in value.items():
            if SECRET_KEY.search(str(key)):
                errors.append(f"{path}.{key}: credentials must not be present in evidence")
            if PERSONAL_KEY.fullmatch(str(key)):
                errors.append(f"{path}.{key}: personal age/identity data is out of scope")
            errors.extend(_scan_forbidden(child, f"{path}.{key}"))
    elif isinstance(value, list):
        for index, child in enumerate(value):
            errors.extend(_scan_forbidden(child, f"{path}[{index}]"))
    return errors


def validate(data: Any) -> list[str]:
    if not isinstance(data, dict):
        return ["input must be a JSON object"]
    errors = _scan_forbidden(data)
    if data.get("schema_version") != SCHEMA_VERSION:
        errors.append(f"schema_version must be {SCHEMA_VERSION!r}")
    repositories = data.get("repositories")
    if not isinstance(repositories, list) or not repositories:
        errors.append("repositories must be a non-empty array")
        return errors
    seen: set[str] = set()
    for i, repo in enumerate(repositories):
        where = f"repositories[{i}]"
        if not isinstance(repo, dict):
            errors.append(f"{where} must be an object")
            continue
        rid = repo.get("repository_id")
        if rid not in REPOSITORIES:
            errors.append(f"{where}.repository_id must identify one of the four Ageless repositories")
            continue
        if rid in seen:
            errors.append(f"duplicate repository_id: {rid}")
        seen.add(rid)
        if repo.get("url") != REPOSITORIES[rid]:
            errors.append(f"{where}.url does not match the configured repository identity")
        revision = repo.get("revision")
        if not isinstance(revision, str) or not SHA.fullmatch(revision):
            errors.append(f"{where}.revision must be a full 40-character commit SHA")
        lineage = repo.get("lineage")
        if not isinstance(lineage, dict):
            errors.append(f"{where}.lineage must be an object")
        else:
            status = lineage.get("status")
            if status not in {"verified_fork", "verified_non_fork", "unknown"}:
                errors.append(f"{where}.lineage.status is invalid")
            if status == "verified_fork" and not _nonempty(lineage.get("parent_repository")):
                errors.append(f"{where}.lineage.parent_repository is required for verified_fork")
            if status == "unknown" and lineage.get("parent_repository"):
                errors.append(f"{where}.lineage cannot claim a parent when status is unknown")
        if not isinstance(repo.get("license"), dict):
            errors.append(f"{where}.license must be an evidence object, not an assumed license")
        if not isinstance(repo.get("build_contract"), dict):
            errors.append(f"{where}.build_contract must be an evidence object")

    catalog = data.get("store_catalog")
    if catalog is not None:
        if not isinstance(catalog, dict):
            errors.append("store_catalog must be an object")
        else:
            packages = catalog.get("packages", [])
            if not isinstance(packages, list):
                errors.append("store_catalog.packages must be an array")
            else:
                package_ids: set[str] = set()
                for i, package in enumerate(packages):
                    where = f"store_catalog.packages[{i}]"
                    if not isinstance(package, dict):
                        errors.append(f"{where} must be an object")
                        continue
                    pid = package.get("package_id")
                    if not _nonempty(pid):
                        errors.append(f"{where}.package_id must be non-empty")
                    elif pid in package_ids:
                        errors.append(f"duplicate package_id: {pid}")
                    else:
                        package_ids.add(pid)
                    if not _nonempty(package.get("version")):
                        errors.append(f"{where}.version must be non-empty")
                    digest = package.get("sha256")
                    if not isinstance(digest, str) or not DIGEST.fullmatch(digest):
                        errors.append(f"{where}.sha256 must be a SHA-256 digest")
                    advisories = package.get("advisories", [])
                    if not isinstance(advisories, list) or any(not _nonempty(x) for x in advisories):
                        errors.append(f"{where}.advisories must be an array of non-empty advisory identifiers")
            signature = catalog.get("signature")
            if not isinstance(signature, dict):
                errors.append("store_catalog.signature must explicitly describe signature evidence")
            elif signature.get("status") not in SIGNATURE_STATES:
                errors.append("store_catalog.signature.status is invalid")
            elif signature.get("status") == "verified" and not _nonempty(signature.get("verification_evidence_ref")):
                errors.append("verified signature status requires a verification_evidence_ref")

    for collection in ("distro_evidence", "hardware_profiles", "policy_claims"):
        value = data.get(collection, [])
        if not isinstance(value, list):
            errors.append(f"{collection} must be an array")
            continue
        for i, item in enumerate(value):
            if not isinstance(item, dict):
                errors.append(f"{collection}[{i}] must be an object")
                continue
            if not _nonempty(item.get("source_repository")):
                errors.append(f"{collection}[{i}].source_repository must be non-empty")
            if collection == "hardware_profiles":
                if item.get("evidence_state") not in {"declared", "tested", "unverified"}:
                    errors.append(f"{collection}[{i}].evidence_state must be declared, tested, or unverified")
                if item.get("evidence_state") == "tested" and not _nonempty(item.get("test_evidence_ref")):
                    errors.append(f"{collection}[{i}] tested state requires test_evidence_ref")
            if collection == "policy_claims":
                if not _nonempty(item.get("claim")) or not _nonempty(item.get("source_ref")):
                    errors.append(f"{collection}[{i}] requires claim and source_ref")
                if item.get("review_state") not in {"unreviewed", "reviewed", "superseded"}:
                    errors.append(f"{collection}[{i}].review_state is invalid")
    return errors


def analyze(data: dict[str, Any]) -> dict[str, Any]:
    repos = sorted(data["repositories"], key=lambda item: item["repository_id"])
    catalog = data.get("store_catalog") or {}
    signature = catalog.get("signature") or {}
    packages = catalog.get("packages", [])
    return {
        "schema_version": SCHEMA_VERSION,
        "engine_id": ENGINE_ID,
        "status": "structurally_valid",
        "execution_enabled": False,
        "network_accessed": False,
        "builds_executed": False,
        "signature_cryptographically_verified": False,
        "source_revisions": [
            {"repository_id": r["repository_id"], "url": r["url"],
             "revision": r["revision"], "lineage_status": r["lineage"]["status"]}
            for r in repos
        ],
        "coverage": {
            "repositories_present": len(repos),
            "repositories_expected": len(REPOSITORIES),
            "all_repositories_pinned": len(repos) == len(REPOSITORIES),
            "distro_evidence_records": len(data.get("distro_evidence", [])),
            "hardware_profiles": len(data.get("hardware_profiles", [])),
            "policy_claims": len(data.get("policy_claims", [])),
            "store_packages": len(packages),
        },
        "store": {
            "signature_input_status": signature.get("status", "missing"),
            "signature_trust": "not_established",
            "package_count": len(packages),
            "advisory_count": sum(len(p.get("advisories", [])) for p in packages),
        },
        "limitations": [
            "Structural validation only; no source checkout or build evidence.",
            "Fork lineage is caller-supplied and not independently authenticated.",
            "A signature status field is not cryptographic verification.",
            "No legal, distro compatibility, hardware support, or package safety conclusion is inferred.",
            "No age or personal identity data is collected, inferred, stored, or transmitted.",
            "No installation, signing, publishing, deployment, mirror write, or privileged OS operation occurs.",
        ],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("snapshot", help="Caller-captured Ageless source evidence JSON")
    parser.add_argument("--output", help="Optional report output path")
    args = parser.parse_args()
    try:
        data = json.loads(Path(args.snapshot).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        print(f"ageless-source: cannot read snapshot: {exc}", file=sys.stderr)
        return 2
    errors = validate(data)
    if errors:
        print(f"ageless-source: rejected ({len(errors)} validation error(s))", file=sys.stderr)
        for error in errors:
            print(f" - {error}", file=sys.stderr)
        return 1
    rendered = json.dumps(analyze(data), indent=2, sort_keys=True) + "\n"
    if args.output:
        Path(args.output).write_text(rendered, encoding="utf-8")
    else:
        sys.stdout.write(rendered)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
