#!/usr/bin/env python3
"""Offline, read-only validator for the FSA DRIPA policy-reference catalogue.

This validates source metadata and status separation only. It does not interpret
law, assess legal compliance, contact Indigenous governments, or infer consent.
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

TOP_LEVEL = {"schema_version", "catalogue_id", "observed_at", "jurisdiction", "instrument", "resources"}
JURISDICTION_FIELDS = {"id", "name", "country"}
INSTRUMENT_FIELDS = {"id", "title", "citation", "assented_on", "in_force_on", "current_as_of", "source_url", "legal_caution"}
RESOURCE_FIELDS = {"id", "title", "canonical_url", "publisher", "resource_type", "source_status", "summary", "last_checked", "provenance"}
PROVENANCE_FIELDS = {"url", "observed_at", "evidence_type"}
RESOURCE_TYPES = {"statute", "government_implementation", "indigenous_government_analysis", "government_policy_statement"}
SOURCE_STATES = {"in_force_as_of_source_date", "implementation_reference", "indigenous_government_perspective", "proposed_repeal_not_enacted"}
EVIDENCE_TYPES = {"current_statute", "government_implementation_page", "indigenous_government_explanation", "government_statement"}
ID_RE = re.compile(r"^[a-z0-9][a-z0-9._-]{1,95}$")
CATALOGUE_RE = re.compile(r"^[a-z0-9][a-z0-9._-]{1,63}$")
SENSITIVE_KEYS = {
    "individual_name", "personal_email", "personal_phone", "indigenous_identity",
    "nation_membership", "status_number", "community_member_record", "student_record",
    "health_record", "case_file", "individual_profile", "consent_record",
}


def _https_url(value: Any, field: str, errors: list[str]) -> None:
    if not isinstance(value, str):
        errors.append(f"{field}: expected URL string")
        return
    parsed = urlsplit(value)
    if parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password:
        errors.append(f"{field}: URL must be HTTPS with a hostname and no embedded credentials")


def _iso_date(value: Any, field: str, errors: list[str]) -> None:
    try:
        if not isinstance(value, str):
            raise ValueError
        date.fromisoformat(value)
    except ValueError:
        errors.append(f"{field}: expected YYYY-MM-DD")


def _timestamp(value: Any, field: str, errors: list[str]) -> None:
    if not isinstance(value, str):
        errors.append(f"{field}: expected ISO-8601 timestamp")
        return
    try:
        datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        errors.append(f"{field}: invalid ISO-8601 timestamp")


def _reject_sensitive(value: Any, path: str, errors: list[str]) -> None:
    if isinstance(value, dict):
        for key, child in value.items():
            normalized = str(key).strip().lower().replace("-", "_")
            if normalized in SENSITIVE_KEYS:
                errors.append(f"{path}.{key}: person-level or community-member sensitive data is forbidden")
            _reject_sensitive(child, f"{path}.{key}", errors)
    elif isinstance(value, list):
        for index, child in enumerate(value):
            _reject_sensitive(child, f"{path}[{index}]", errors)


def validate_catalogue(data: Any) -> list[str]:
    errors: list[str] = []
    if not isinstance(data, dict):
        return ["catalogue: expected object"]
    _reject_sensitive(data, "catalogue", errors)
    unknown = set(data) - TOP_LEVEL
    missing = TOP_LEVEL - set(data)
    if unknown:
        errors.append(f"catalogue: unknown fields: {', '.join(sorted(unknown))}")
    if missing:
        errors.append(f"catalogue: missing fields: {', '.join(sorted(missing))}")
    if isinstance(data.get("schema_version"), bool) or data.get("schema_version") != 1:
        errors.append("schema_version: only version 1 is supported")
    cid = data.get("catalogue_id")
    if not isinstance(cid, str) or not CATALOGUE_RE.fullmatch(cid):
        errors.append("catalogue_id: invalid stable identifier")
    _timestamp(data.get("observed_at"), "observed_at", errors)

    jurisdiction = data.get("jurisdiction")
    if not isinstance(jurisdiction, dict):
        errors.append("jurisdiction: expected object")
    else:
        if set(jurisdiction) != JURISDICTION_FIELDS:
            errors.append("jurisdiction: fields must be exactly id, name, country")
        for field in JURISDICTION_FIELDS:
            if not isinstance(jurisdiction.get(field), str) or not jurisdiction[field].strip():
                errors.append(f"jurisdiction.{field}: expected non-empty string")

    instrument = data.get("instrument")
    if not isinstance(instrument, dict):
        errors.append("instrument: expected object")
    else:
        if set(instrument) != INSTRUMENT_FIELDS:
            errors.append("instrument: unexpected or missing fields")
        for field in ("id", "title", "citation", "legal_caution"):
            if not isinstance(instrument.get(field), str) or not instrument[field].strip():
                errors.append(f"instrument.{field}: expected non-empty string")
        for field in ("assented_on", "in_force_on", "current_as_of"):
            _iso_date(instrument.get(field), f"instrument.{field}", errors)
        _https_url(instrument.get("source_url"), "instrument.source_url", errors)
        if instrument.get("id") != "bc-dripa-2019":
            errors.append("instrument.id: expected the British Columbia DRIPA identifier")
        if instrument.get("citation") != "SBC 2019, c 44":
            errors.append("instrument.citation: expected SBC 2019, c 44")

    resources = data.get("resources")
    if not isinstance(resources, list) or not resources:
        errors.append("resources: expected non-empty array")
        return errors
    seen: set[str] = set()
    statuses: dict[str, int] = {}
    for index, item in enumerate(resources):
        prefix = f"resources[{index}]"
        if not isinstance(item, dict):
            errors.append(f"{prefix}: expected object")
            continue
        unknown_fields = set(item) - RESOURCE_FIELDS
        missing_fields = RESOURCE_FIELDS - set(item)
        if unknown_fields:
            errors.append(f"{prefix}: unknown fields: {', '.join(sorted(unknown_fields))}")
        if missing_fields:
            errors.append(f"{prefix}: missing fields: {', '.join(sorted(missing_fields))}")
        rid = item.get("id")
        if not isinstance(rid, str) or not ID_RE.fullmatch(rid):
            errors.append(f"{prefix}.id: invalid stable identifier")
        elif rid in seen:
            errors.append(f"{prefix}.id: duplicate resource identifier")
        else:
            seen.add(rid)
        for field, limit in (("title", 240), ("publisher", 200), ("summary", 1200)):
            value = item.get(field)
            if not isinstance(value, str) or not value.strip() or len(value) > limit:
                errors.append(f"{prefix}.{field}: expected non-empty string of at most {limit} characters")
        _https_url(item.get("canonical_url"), f"{prefix}.canonical_url", errors)
        if not isinstance(item.get("resource_type"), str) or item.get("resource_type") not in RESOURCE_TYPES:
            errors.append(f"{prefix}.resource_type: unsupported type")
        state = item.get("source_status")
        if not isinstance(state, str) or state not in SOURCE_STATES:
            errors.append(f"{prefix}.source_status: unsupported state")
        else:
            statuses[state] = statuses.get(state, 0) + 1
        _timestamp(item.get("last_checked"), f"{prefix}.last_checked", errors)
        provenance = item.get("provenance")
        if not isinstance(provenance, list) or not provenance:
            errors.append(f"{prefix}.provenance: expected non-empty array")
            continue
        for pindex, evidence in enumerate(provenance):
            ep = f"{prefix}.provenance[{pindex}]"
            if not isinstance(evidence, dict) or set(evidence) != PROVENANCE_FIELDS:
                errors.append(f"{ep}: fields must be exactly url, observed_at, evidence_type")
                continue
            _https_url(evidence.get("url"), f"{ep}.url", errors)
            _timestamp(evidence.get("observed_at"), f"{ep}.observed_at", errors)
            if not isinstance(evidence.get("evidence_type"), str) or evidence.get("evidence_type") not in EVIDENCE_TYPES:
                errors.append(f"{ep}.evidence_type: unsupported type")

    # A repeal announcement must never be collapsed into the statute's legal status.
    if statuses.get("proposed_repeal_not_enacted", 0) and not statuses.get("in_force_as_of_source_date", 0):
        errors.append("status: proposed repeal must remain separate from the in-force statute record")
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
        "legal_compliance_assessment": False,
    }
    print(json.dumps(report, ensure_ascii=False, sort_keys=True))
    return 0 if not errors else 2


if __name__ == "__main__":
    raise SystemExit(main())
