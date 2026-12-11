#!/usr/bin/env python3
"""Offline validator for metadata-only SOGI educational-resource catalogues.

This module deliberately performs no network requests and writes no files.
It is a bounded contract-validation component, not a web scraper or people
classification system.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import date, datetime
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

TOP_LEVEL = {"schema_version", "catalogue_id", "observed_at", "resources"}
RESOURCE_FIELDS = {
    "id", "title", "canonical_url", "publisher", "resource_type", "audiences",
    "regions", "languages", "published_on", "explicit_suitability_note",
    "license_status", "license_url", "source_status", "source_status_note",
    "last_checked", "provenance",
}
PROVENANCE_FIELDS = {"url", "observed_at", "evidence_type"}
RESOURCE_TYPES = {
    "teaching_resource", "educator_guidance", "family_information", "research",
    "policy_reference", "organization_information", "other",
}
AUDIENCES = {"educator", "student", "family_caregiver", "school_leader", "community", "general"}
LICENSE_STATES = {"verified", "not_stated", "restricted", "unknown"}
SOURCE_STATES = {"active", "transitioning", "unavailable", "policy_changed", "unknown"}
EVIDENCE_TYPES = {"publisher_page", "publisher_update", "institutional_research", "public_policy_statement", "other"}
SENSITIVE_KEYS = {
    "student_id", "student_record", "student_records", "sexual_orientation",
    "gender_identity", "gender_expression", "family_status", "personal_email",
    "personal_phone", "case_report", "classroom_roster", "individual_profile",
}
ID_RE = re.compile(r"^[a-z0-9][a-z0-9._-]{1,95}$")
CATALOGUE_RE = re.compile(r"^[a-z0-9][a-z0-9._-]{1,63}$")
LANG_RE = re.compile(r"^[a-z]{2,3}(-[A-Z]{2})?$")


def _is_enum(value: Any, allowed: set[str]) -> bool:
    return isinstance(value, str) and value in allowed


def _timestamp(value: Any, field: str, errors: list[str]) -> None:
    if not isinstance(value, str):
        errors.append(f"{field}: expected ISO-8601 string")
        return
    try:
        datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        errors.append(f"{field}: invalid ISO-8601 timestamp")


def _https_url(value: Any, field: str, errors: list[str]) -> None:
    if not isinstance(value, str):
        errors.append(f"{field}: expected URL string")
        return
    parsed = urlsplit(value)
    if parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password:
        errors.append(f"{field}: URL must be HTTPS with a hostname and no embedded credentials")


def _reject_sensitive_keys(value: Any, path: str, errors: list[str]) -> None:
    if isinstance(value, dict):
        for key, child in value.items():
            normalized = str(key).strip().lower().replace("-", "_")
            if normalized in SENSITIVE_KEYS:
                errors.append(f"{path}.{key}: person-level sensitive data field is forbidden")
            _reject_sensitive_keys(child, f"{path}.{key}", errors)
    elif isinstance(value, list):
        for index, child in enumerate(value):
            _reject_sensitive_keys(child, f"{path}[{index}]", errors)


def validate_catalogue(data: Any) -> list[str]:
    """Return deterministic validation errors; an empty list means valid metadata."""
    errors: list[str] = []
    if not isinstance(data, dict):
        return ["catalogue: expected object"]
    _reject_sensitive_keys(data, "catalogue", errors)
    unknown_top = set(data) - TOP_LEVEL
    missing_top = TOP_LEVEL - set(data)
    if unknown_top:
        errors.append(f"catalogue: unknown fields: {', '.join(sorted(unknown_top))}")
    if missing_top:
        errors.append(f"catalogue: missing fields: {', '.join(sorted(missing_top))}")
    if isinstance(data.get("schema_version"), bool) or data.get("schema_version") != 1:
        errors.append("schema_version: only version 1 is supported")
    catalogue_id = data.get("catalogue_id")
    if not isinstance(catalogue_id, str) or not CATALOGUE_RE.fullmatch(catalogue_id):
        errors.append("catalogue_id: invalid stable identifier")
    _timestamp(data.get("observed_at"), "observed_at", errors)
    resources = data.get("resources")
    if not isinstance(resources, list):
        errors.append("resources: expected array")
        return errors
    seen_ids: set[str] = set()
    for index, item in enumerate(resources):
        prefix = f"resources[{index}]"
        if not isinstance(item, dict):
            errors.append(f"{prefix}: expected object")
            continue
        unknown = set(item) - RESOURCE_FIELDS
        if unknown:
            errors.append(f"{prefix}: unknown fields: {', '.join(sorted(unknown))}")
        required = RESOURCE_FIELDS - {"published_on", "explicit_suitability_note", "license_url", "source_status_note"}
        missing = required - set(item)
        if missing:
            errors.append(f"{prefix}: missing fields: {', '.join(sorted(missing))}")
        resource_id = item.get("id")
        if not isinstance(resource_id, str) or not ID_RE.fullmatch(resource_id):
            errors.append(f"{prefix}.id: invalid stable identifier")
        elif resource_id in seen_ids:
            errors.append(f"{prefix}.id: duplicate resource identifier")
        else:
            seen_ids.add(resource_id)
        for field, maximum in (("title", 240), ("publisher", 160)):
            value = item.get(field)
            if not isinstance(value, str) or not value.strip() or len(value) > maximum:
                errors.append(f"{prefix}.{field}: expected non-empty string of at most {maximum} characters")
        _https_url(item.get("canonical_url"), f"{prefix}.canonical_url", errors)
        if not _is_enum(item.get("resource_type"), RESOURCE_TYPES):
            errors.append(f"{prefix}.resource_type: unsupported resource type")
        for field, allowed in (("audiences", AUDIENCES),):
            value = item.get(field)
            if not isinstance(value, list) or any(not isinstance(entry, str) for entry in value) or len(value) != len(set(value)):
                errors.append(f"{prefix}.{field}: expected unique array")
            elif any(not _is_enum(entry, allowed) for entry in value):
                errors.append(f"{prefix}.{field}: unsupported value")
        for field in ("regions", "languages"):
            value = item.get(field)
            if not isinstance(value, list) or any(not isinstance(entry, str) or not entry.strip() for entry in value):
                errors.append(f"{prefix}.{field}: expected array of non-empty strings")
            elif len(value) != len(set(value)):
                errors.append(f"{prefix}.{field}: duplicate values")
        if isinstance(item.get("languages"), list) and any(not LANG_RE.fullmatch(v) for v in item["languages"] if isinstance(v, str)):
            errors.append(f"{prefix}.languages: expected BCP-47-like language tags")
        if "published_on" in item:
            try:
                date.fromisoformat(item["published_on"])
            except (TypeError, ValueError):
                errors.append(f"{prefix}.published_on: expected YYYY-MM-DD")
        note = item.get("explicit_suitability_note")
        if note is not None and (not isinstance(note, str) or len(note) > 500):
            errors.append(f"{prefix}.explicit_suitability_note: invalid or too long")
        if not _is_enum(item.get("license_status"), LICENSE_STATES):
            errors.append(f"{prefix}.license_status: unsupported state")
        if "license_url" in item:
            _https_url(item["license_url"], f"{prefix}.license_url", errors)
        if not _is_enum(item.get("source_status"), SOURCE_STATES):
            errors.append(f"{prefix}.source_status: unsupported state")
        status_note = item.get("source_status_note")
        if status_note is not None and (not isinstance(status_note, str) or len(status_note) > 1000):
            errors.append(f"{prefix}.source_status_note: invalid or too long")
        _timestamp(item.get("last_checked"), f"{prefix}.last_checked", errors)
        provenance = item.get("provenance")
        if not isinstance(provenance, list) or not provenance:
            errors.append(f"{prefix}.provenance: expected non-empty array")
            continue
        for pindex, evidence in enumerate(provenance):
            ep = f"{prefix}.provenance[{pindex}]"
            if not isinstance(evidence, dict):
                errors.append(f"{ep}: expected object")
                continue
            if set(evidence) != PROVENANCE_FIELDS:
                errors.append(f"{ep}: fields must be exactly {', '.join(sorted(PROVENANCE_FIELDS))}")
            _https_url(evidence.get("url"), f"{ep}.url", errors)
            _timestamp(evidence.get("observed_at"), f"{ep}.observed_at", errors)
            if not _is_enum(evidence.get("evidence_type"), EVIDENCE_TYPES):
                errors.append(f"{ep}.evidence_type: unsupported evidence type")
    return errors


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("catalogue", type=Path, help="local JSON catalogue file")
    args = parser.parse_args(argv)
    try:
        data = json.loads(args.catalogue.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        print(json.dumps({"valid": False, "errors": [f"input: {exc}"], "network_access": False, "side_effects": "none"}))
        return 2
    errors = validate_catalogue(data)
    report = {
        "valid": not errors,
        "resource_count": len(data.get("resources", [])) if isinstance(data, dict) and isinstance(data.get("resources"), list) else 0,
        "errors": errors,
        "network_access": False,
        "side_effects": "none",
    }
    print(json.dumps(report, ensure_ascii=False, sort_keys=True))
    return 0 if not errors else 2


if __name__ == "__main__":
    raise SystemExit(main())
