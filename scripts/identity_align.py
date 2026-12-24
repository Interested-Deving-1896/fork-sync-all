#!/usr/bin/env python3
"""Offline, deterministic evaluator for Agnostic Identity Envelope records.

Input is a JSON object with a "records" array. No network, provider API,
filesystem mutation, or inferred identity mapping is performed.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

DIGEST_RE = re.compile(r"^[a-f0-9]{64}$")
STATUSES = {
    "resolved", "aligned", "divergent", "ambiguous", "stale",
    "missing", "conflicting", "unsupported", "needs-review",
}


def _nonempty(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


def evaluate(document: dict[str, Any]) -> dict[str, Any]:
    records = document.get("records")
    if not isinstance(records, list):
        raise ValueError("input must contain a records array")

    rows: list[dict[str, Any]] = []
    by_canonical: dict[str, list[int]] = {}
    by_native: dict[tuple[str, str, str], list[int]] = {}

    for index, record in enumerate(records):
        if not isinstance(record, dict):
            rows.append({
                "index": index, "canonical_id": None, "status": "conflicting",
                "reason_codes": ["record-not-object"],
            })
            continue

        reasons = set(record.get("reason_codes", [])) if isinstance(record.get("reason_codes", []), list) else set()
        required = ("schema_version", "identity_domain", "entity_kind", "authority", "canonical_id", "status")
        for key in required:
            if key not in record:
                reasons.add("missing-" + key.replace("_", "-"))
        if record.get("schema_version") != "1.0.0":
            reasons.add("unsupported-schema-version")
        for key in ("identity_domain", "entity_kind", "canonical_id"):
            if not _nonempty(record.get(key)):
                reasons.add("invalid-" + key.replace("_", "-"))

        authority = record.get("authority")
        if not isinstance(authority, dict) or not _nonempty(authority.get("kind")) or not _nonempty(authority.get("namespace")):
            reasons.add("invalid-authority")

        status = record.get("status")
        if status not in STATUSES:
            reasons.add("invalid-status")
        if reasons and status in {"resolved", "aligned"}:
            status = "needs-review"

        digest = record.get("content_digest")
        if digest is not None:
            if not isinstance(digest, dict) or digest.get("algorithm") != "sha256" or not DIGEST_RE.fullmatch(str(digest.get("value", ""))) or not _nonempty(digest.get("subject")):
                reasons.add("invalid-content-digest")

        for locator in record.get("locators", []) if isinstance(record.get("locators", []), list) else []:
            if not isinstance(locator, dict) or not _nonempty(locator.get("kind")) or not _nonempty(locator.get("value")) or locator.get("mutable") is not True:
                reasons.add("invalid-mutable-locator")

        native = record.get("native_identifiers", [])
        if not isinstance(native, list):
            reasons.add("invalid-native-identifiers")
            native = []
        for item in native:
            if not isinstance(item, dict) or not all(_nonempty(item.get(k)) for k in ("system", "kind", "value")):
                reasons.add("invalid-native-identifier")
                continue
            if item.get("immutable") is True:
                key = (item["system"], item["kind"], item["value"])
                by_native.setdefault(key, []).append(index)

        canonical = record.get("canonical_id") if _nonempty(record.get("canonical_id")) else None
        if canonical:
            namespace = authority.get("namespace", "") if isinstance(authority, dict) else ""
            key = namespace + "|" + str(record.get("entity_kind", "")) + "|" + canonical
            by_canonical.setdefault(key, []).append(index)

        rows.append({
            "index": index,
            "canonical_id": canonical,
            "status": status if status in STATUSES else "needs-review",
            "reason_codes": sorted(reasons),
        })

    for indexes in by_canonical.values():
        if len(indexes) > 1:
            for index in indexes:
                rows[index]["status"] = "conflicting"
                rows[index]["reason_codes"] = sorted(set(rows[index]["reason_codes"]) | {"duplicate-canonical-claim"})

    for indexes in by_native.values():
        if len(indexes) > 1:
            for index in indexes:
                rows[index]["status"] = "conflicting"
                rows[index]["reason_codes"] = sorted(set(rows[index]["reason_codes"]) | {"duplicate-immutable-native-id"})

    known = {row["canonical_id"] for row in rows if row["canonical_id"]}
    for index, record in enumerate(records):
        if not isinstance(record, dict):
            continue
        relationships = record.get("relationships", [])
        if not isinstance(relationships, list):
            rows[index]["status"] = "conflicting"
            rows[index]["reason_codes"] = sorted(set(rows[index]["reason_codes"]) | {"invalid-relationships"})
            continue
        for relationship in relationships:
            if not isinstance(relationship, dict) or not _nonempty(relationship.get("type")) or not _nonempty(relationship.get("target")):
                rows[index]["status"] = "conflicting"
                rows[index]["reason_codes"] = sorted(set(rows[index]["reason_codes"]) | {"invalid-relationship"})
            elif relationship["target"] not in known:
                if rows[index]["status"] != "conflicting":
                    rows[index]["status"] = "needs-review"
                rows[index]["reason_codes"] = sorted(set(rows[index]["reason_codes"]) | {"unresolved-relationship-target"})

    rows.sort(key=lambda row: (
        row.get("canonical_id") or "",
        row.get("index", -1),
        row.get("status", ""),
        ",".join(row.get("reason_codes", [])),
    ))
    counts: dict[str, int] = {}
    for row in rows:
        counts[row["status"]] = counts.get(row["status"], 0) + 1
    return {
        "report_version": "1.0.0",
        "mode": "offline-read-only",
        "records": rows,
        "summary": {"total": len(rows), "by_status": dict(sorted(counts.items()))},
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path, help="JSON file containing a records array")
    args = parser.parse_args(argv)
    try:
        document = json.loads(args.input.read_text(encoding="utf-8"))
        if not isinstance(document, dict):
            raise ValueError("input root must be an object")
        report = evaluate(document)
    except (OSError, json.JSONDecodeError, ValueError) as error:
        print(f"identity evaluation failed: {error}", file=sys.stderr)
        return 2
    print(json.dumps(report, sort_keys=True, separators=(",", ":")))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
