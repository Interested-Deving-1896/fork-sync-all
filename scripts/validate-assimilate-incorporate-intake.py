#!/usr/bin/env python3
"""Validate AAIE intake records without network access or source execution."""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from urllib.parse import urlparse

SCHEMA_VERSION = 1
INTAKE_ID = re.compile(r"^[a-z0-9][a-z0-9._-]{2,95}$")
SHA256 = re.compile(r"^[a-fA-F0-9]{64}$")
KINDS = {"repository", "release", "package", "api", "standard", "workflow", "document", "advisory", "dataset", "other"}
DISPOSITIONS = {"accept", "accept_with_conditions", "defer", "reject", "needs_human_review"}
ASSESSMENT_ENUMS = {
    "status": {"not_started", "in_progress", "complete", "blocked"},
    "provenance": {"verified", "partial", "unknown", "failed"},
    "license": {"compatible", "conditional", "unknown", "incompatible"},
    "security": {"no_known_issue", "findings", "unknown", "blocked"},
    "compatibility": {"compatible", "adaptation_required", "incompatible", "unknown"},
}


def validate(record: object) -> list[str]:
    errors: list[str] = []
    if not isinstance(record, dict):
        return ["record must be a JSON object"]

    def require_object(key: str, required: set[str]) -> dict:
        value = record.get(key)
        if not isinstance(value, dict):
            errors.append(f"{key} must be an object")
            return {}
        missing = required - value.keys()
        if missing:
            errors.append(f"{key} missing required fields: {', '.join(sorted(missing))}")
        return value

    if record.get("schema_version") != SCHEMA_VERSION:
        errors.append("schema_version must equal 1")
    intake_id = record.get("intake_id")
    if not isinstance(intake_id, str) or not INTAKE_ID.fullmatch(intake_id):
        errors.append("intake_id has invalid format")

    source = require_object("source", {"kind", "name", "canonical_url", "revision"})
    if source.get("kind") not in KINDS:
        errors.append("source.kind is not supported")
    for key in ("name", "revision"):
        if not isinstance(source.get(key), str) or not source[key].strip():
            errors.append(f"source.{key} must be a non-empty string")
    url = source.get("canonical_url")
    parsed = urlparse(url) if isinstance(url, str) else None
    if not parsed or parsed.scheme not in {"http", "https"} or not parsed.netloc:
        errors.append("source.canonical_url must be an absolute HTTP(S) URL")
    digest = source.get("content_sha256")
    if digest is not None and (not isinstance(digest, str) or not SHA256.fullmatch(digest)):
        errors.append("source.content_sha256 must be a 64-character SHA-256 hex digest")

    destination = require_object("requested_destination", {"repository", "area"})
    for key in ("repository", "area"):
        if not isinstance(destination.get(key), str) or not destination[key].strip():
            errors.append(f"requested_destination.{key} must be a non-empty string")

    capabilities = record.get("capabilities")
    if not isinstance(capabilities, list) or not capabilities:
        errors.append("capabilities must be a non-empty array")
    elif any(not isinstance(item, str) or not item.strip() for item in capabilities):
        errors.append("capabilities entries must be non-empty strings")
    elif len(set(capabilities)) != len(capabilities):
        errors.append("capabilities entries must be unique")

    assessment = require_object(
        "assessment",
        {"status", "provenance", "license", "security", "compatibility", "coverage_gaps", "risks"},
    )
    for key, allowed in ASSESSMENT_ENUMS.items():
        if assessment.get(key) not in allowed:
            errors.append(f"assessment.{key} has an unsupported value")
    for key in ("coverage_gaps", "risks"):
        if not isinstance(assessment.get(key), list) or any(not isinstance(x, str) for x in assessment.get(key, [])):
            errors.append(f"assessment.{key} must be an array of strings")

    if record.get("disposition") not in DISPOSITIONS:
        errors.append("disposition is not supported")
    if "conditions" in record and (
        not isinstance(record["conditions"], list)
        or any(not isinstance(x, str) for x in record["conditions"])
    ):
        errors.append("conditions must be an array of strings")

    authorization = require_object(
        "authorization", {"gate", "write_scope", "independent_review_required"}
    )
    if authorization.get("gate") != "FSA-1011":
        errors.append("authorization.gate must be FSA-1011")
    if authorization.get("write_scope") not in {"none", "branch_and_draft_pr", "explicitly_authorized"}:
        errors.append("authorization.write_scope is invalid")
    if authorization.get("independent_review_required") is not True:
        errors.append("independent review must remain required")

    if record.get("disposition") == "accept" and (
        assessment.get("status") != "complete"
        or assessment.get("provenance") != "verified"
        or assessment.get("license") != "compatible"
        or assessment.get("security") != "no_known_issue"
        or assessment.get("compatibility") != "compatible"
        or assessment.get("coverage_gaps")
    ):
        errors.append("accept requires complete assessment, verified provenance, compatible license and interfaces, no known security issue, and zero coverage gaps")

    if record.get("disposition") == "accept_with_conditions" and not record.get("conditions"):
        errors.append("accept_with_conditions requires at least one condition")

    plan = record.get("integration_plan", [])
    if not isinstance(plan, list):
        errors.append("integration_plan must be an array")
    else:
        for index, item in enumerate(plan):
            if not isinstance(item, dict) or not all(
                isinstance(item.get(field), str) and item[field].strip()
                for field in ("action", "verification")
            ) or not isinstance(item.get("step"), int) or item["step"] < 1:
                errors.append(f"integration_plan[{index}] requires positive step, action, and verification")

    return errors


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("record", type=Path, help="JSON intake record")
    args = parser.parse_args(argv)
    try:
        record = json.loads(args.record.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        print(f"invalid input: {exc}", file=sys.stderr)
        return 2
    errors = validate(record)
    if errors:
        for error in errors:
            print(f"ERROR: {error}", file=sys.stderr)
        return 1
    print("AAIE intake record is structurally valid; this is not an approval to incorporate.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
