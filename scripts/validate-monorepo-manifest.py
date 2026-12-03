#!/usr/bin/env python3
"""Validate an FSA monorepo assembly manifest before planning any writes.

This validator is deliberately fail-closed. It validates the JSON Schema and
adds semantic checks that are important for safe source composition. It does
not clone repositories, approve sources, or perform imports.
"""
from __future__ import annotations

import argparse
import json
from datetime import datetime
import re
import sys
from pathlib import PurePosixPath
from urllib.parse import urlparse

import yaml
from jsonschema import Draft202012Validator, FormatChecker

SCHEMA_DEFAULT = "schemas/monorepo-manifest.schema.json"
SHA_RE = re.compile(r"^[0-9a-f]{40}$")
REPOSITORY_RE = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")


def _fail(errors: list[str], message: str) -> None:
    errors.append(message)


def _safe_destination(value: str) -> bool:
    if not value or value.startswith("/") or "\\" in value:
        return False
    parts = value.split("/")
    if any(part in ("", ".", "..", ".git") for part in parts):
        return False
    if any(":" in part or any(ord(char) < 32 for char in part) for part in parts):
        return False
    return True


def validate_manifest(manifest: object, schema: object) -> list[str]:
    errors: list[str] = []
    validator = Draft202012Validator(schema, format_checker=FormatChecker())
    for error in sorted(validator.iter_errors(manifest), key=lambda e: list(map(str, e.path))):
        location = ".".join(str(part) for part in error.absolute_path) or "<root>"
        _fail(errors, f"schema: {location}: {error.message}")

    if not isinstance(manifest, dict):
        return errors

    project = manifest.get("project", {})
    project_status = project.get("status") if isinstance(project, dict) else None
    if isinstance(project, dict):
        destination = project.get("destination")
        if destination and destination.count("/") != 1:
            _fail(errors, "project.destination must be owner/repository")

    sources = manifest.get("individual_sources", [])
    if not isinstance(sources, list):
        return errors

    seen_repositories: set[str] = set()
    seen_destinations: set[str] = set()
    approved_count = 0
    for index, source in enumerate(sources):
        if not isinstance(source, dict):
            continue
        prefix = f"individual_sources[{index}]"
        repository = source.get("repository")
        if isinstance(repository, str):
            if not REPOSITORY_RE.fullmatch(repository):
                _fail(errors, f"{prefix}: repository must be canonical owner/name")
            key = repository.casefold()
            if key in seen_repositories:
                _fail(errors, f"{prefix}: duplicate repository {repository!r}")
            seen_repositories.add(key)

        status = source.get("status")
        destination = source.get("destination")
        if status == "approved":
            approved_count += 1
            if not isinstance(destination, str) or not destination.strip():
                _fail(errors, f"{prefix}: approved source requires a non-empty destination")
            if not isinstance(source.get("license"), str) or not source["license"].strip():
                _fail(errors, f"{prefix}: approved source requires license evidence")
            if not isinstance(source.get("source_commit"), str) or not SHA_RE.fullmatch(source["source_commit"]):
                _fail(errors, f"{prefix}: approved source requires a pinned 40-character lowercase commit SHA")
            evidence = source.get("evidence")
            if not isinstance(evidence, list) or not evidence:
                _fail(errors, f"{prefix}: approved source requires non-empty evidence references")
            else:
                for item in evidence:
                    parsed = urlparse(item) if isinstance(item, str) else None
                    if not parsed or parsed.scheme != "https" or not parsed.netloc:
                        _fail(errors, f"{prefix}: approved-source evidence must use absolute HTTPS URLs")
                        break
            approval = source.get("approval")
            if not isinstance(approval, dict):
                _fail(errors, f"{prefix}: approved source requires a source-level approval record")
            else:
                if not isinstance(approval.get("approved_by"), str) or not approval["approved_by"].strip():
                    _fail(errors, f"{prefix}: approval record requires approved_by")
                timestamp = approval.get("approved_at")
                try:
                    parsed_time = datetime.fromisoformat(timestamp.replace("Z", "+00:00")) if isinstance(timestamp, str) else None
                    if parsed_time is None or parsed_time.tzinfo is None:
                        raise ValueError("timezone required")
                except ValueError:
                    _fail(errors, f"{prefix}: approval record requires an ISO-8601 approved_at timestamp with timezone")
                approval_url = approval.get("evidence_url")
                parsed_url = urlparse(approval_url) if isinstance(approval_url, str) else None
                if not parsed_url or parsed_url.scheme != "https" or not parsed_url.netloc:
                    _fail(errors, f"{prefix}: approval record requires an absolute HTTPS evidence_url")

        if destination is not None:
            if not isinstance(destination, str) or not _safe_destination(destination):
                _fail(errors, f"{prefix}: unsafe destination path {destination!r}")
                continue
            normalized = str(PurePosixPath(destination)).casefold()
            if normalized in seen_destinations:
                _fail(errors, f"{prefix}: duplicate destination path {destination!r}")
            for existing in seen_destinations:
                if normalized.startswith(existing + "/") or existing.startswith(normalized + "/"):
                    _fail(errors, f"{prefix}: destination overlaps another source path {destination!r}")
            seen_destinations.add(normalized)

    if approved_count and project_status != "approved":
        _fail(errors, "project.status must be 'approved' before any individual source can be approved")

    # Organization roots are inventory-only and must remain GitHub organization URLs.
    organization_sources = manifest.get("organization_sources", [])
    if not isinstance(organization_sources, list):
        return errors
    for index, source in enumerate(organization_sources):
        if not isinstance(source, dict):
            continue
        url = source.get("url", "")
        parsed = urlparse(url) if isinstance(url, str) else None
        if parsed and (parsed.scheme != "https" or parsed.netloc.lower() != "github.com" or parsed.path.count("/") != 1):
            _fail(errors, f"organization_sources[{index}]: expected https://github.com/<owner> inventory URL")
        if source.get("status") not in ("inventory-required", "inventory-complete"):
            _fail(errors, f"organization_sources[{index}]: organization roots cannot be import approvals")

    return errors


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", required=True)
    parser.add_argument("--schema", default=SCHEMA_DEFAULT)
    args = parser.parse_args()
    try:
        with open(args.manifest, encoding="utf-8") as stream:
            manifest = yaml.safe_load(stream)
        with open(args.schema, encoding="utf-8") as stream:
            schema = json.load(stream)
    except (OSError, UnicodeError, json.JSONDecodeError, yaml.YAMLError) as exc:
        print(f"manifest validation could not read inputs: {exc}", file=sys.stderr)
        return 2

    errors = validate_manifest(manifest, schema)
    if errors:
        for error in errors:
            print(f"ERROR: {error}", file=sys.stderr)
        print(f"Manifest rejected ({len(errors)} error(s)).", file=sys.stderr)
        return 1
    print(f"Manifest valid: {args.manifest}")
    print("No source approval, repository writes, or imports were performed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
