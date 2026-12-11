#!/usr/bin/env python3
"""Offline, bounded AFPIO input validator and normalizer.

Payloads are data only: this module never evaluates instructions, opens network
connections, dereferences source references, invokes tools, or mutates providers.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import re
import sys
from pathlib import Path
from typing import Any

SECRET_KEY = re.compile(r"(token|secret|password|authorization|private[_-]?key|cookie|api[_-]?key)", re.I)
ALLOWED_ORIGINS = {"user_supplied", "provider_supplied", "generated", "extracted", "transformed"}
ALLOWED_TRUST = {"untrusted", "validated", "verified"}
MAX_INPUT_BYTES = 1_000_000
MAX_DEPTH = 32
MAX_NODES = 50_000


def canonical_json(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)


def check_serialized_size(value: Any, label: str = "payload") -> None:
    """Reject non-JSON values and serialized values above the shared byte limit."""
    try:
        size = len(canonical_json(value).encode("utf-8"))
    except (TypeError, ValueError, UnicodeEncodeError):
        raise ValueError(f"{label} must contain valid JSON-compatible values") from None
    if size > MAX_INPUT_BYTES:
        raise ValueError(f"{label} exceeds the 1 MB limit")


def redact(value: Any) -> tuple[Any, bool]:
    """Return a safe derivative; secret-like object keys are omitted recursively."""
    changed = False
    if isinstance(value, dict):
        safe = {}
        for key, item in value.items():
            if SECRET_KEY.search(str(key)):
                changed = True
                continue
            safe_item, item_changed = redact(item)
            safe[str(key)] = safe_item
            changed = changed or item_changed
        return safe, changed
    if isinstance(value, list):
        safe_items = []
        for item in value:
            safe_item, item_changed = redact(item)
            safe_items.append(safe_item)
            changed = changed or item_changed
        return safe_items, changed
    return value, False


def check_bounds(value: Any, depth: int = 0, counter: list[int] | None = None) -> None:
    if counter is None:
        counter = [0]
    counter[0] += 1
    if depth > MAX_DEPTH:
        raise ValueError("payload nesting exceeds the configured depth limit")
    if counter[0] > MAX_NODES:
        raise ValueError("payload exceeds the configured node limit")
    if isinstance(value, dict):
        for key, item in value.items():
            if not isinstance(key, str):
                raise ValueError("object keys must be strings")
            check_bounds(item, depth + 1, counter)
    elif isinstance(value, list):
        for item in value:
            check_bounds(item, depth + 1, counter)
    elif isinstance(value, float) and (value != value or value in (float("inf"), float("-inf"))):
        raise ValueError("non-finite numbers are not supported")


def validate_input(record: Any) -> list[str]:
    errors: list[str] = []
    if not isinstance(record, dict):
        return ["input envelope must be a JSON object"]
    required = ("schema_version", "input_id", "content_type", "origin", "trust", "payload")
    allowed = set(required) | {"encoding", "source_ref", "schema_ref", "correlation_id", "idempotency_key", "metadata"}
    for key in required:
        if key not in record:
            errors.append(f"missing required field: {key}")
    unknown = sorted(set(record) - allowed)
    if unknown:
        errors.append("unsupported envelope fields: " + ", ".join(str(key) for key in unknown))
    encoding = record.get("encoding")
    if encoding is not None and (not isinstance(encoding, str) or not encoding.strip() or len(encoding) > 40):
        errors.append("encoding must be a non-empty string of at most 40 characters")
    if record.get("schema_version") != "1.0":
        errors.append("schema_version must be 1.0")
    input_id = record.get("input_id")
    if not isinstance(input_id, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._:/-]{7,199}", input_id):
        errors.append("input_id must be a safe 8-200 character identifier")
    value = record.get("content_type")
    if not isinstance(value, str) or not value.strip() or len(value) > 160:
        errors.append("content_type must be a non-empty string of at most 160 characters")
    origin = record.get("origin")
    if not isinstance(origin, str) or origin not in ALLOWED_ORIGINS:
        errors.append("origin is not supported")
    trust = record.get("trust")
    if not isinstance(trust, str) or trust not in ALLOWED_TRUST:
        errors.append("trust is not supported")
    for key in ("source_ref", "schema_ref"):
        value = record.get(key)
        if value is not None and (not isinstance(value, str) or len(value) > 1000):
            errors.append(f"{key} must be a string within its 1000-character limit")
    for key in ("correlation_id", "idempotency_key"):
        value = record.get(key)
        if value is not None and (not isinstance(value, str) or len(value) > 200):
            errors.append(f"{key} must be a string within its 200-character limit")
    metadata = record.get("metadata", {})
    if not isinstance(metadata, dict) or len(metadata) > 100:
        errors.append("metadata must be an object with at most 100 properties")
    return errors



MAX_CSV_ROWS = 10_000
MAX_CSV_COLUMNS = 256
MAX_CSV_FIELD_CHARS = 65_536


def parse_csv_payload(payload: Any) -> list[dict[str, str]]:
    """Parse bounded CSV text into records; never evaluates cell contents."""
    if not isinstance(payload, str):
        raise ValueError("text/csv payload must be a string")
    if len(payload.encode("utf-8")) > MAX_INPUT_BYTES:
        raise ValueError("CSV payload exceeds the 1 MB limit")
    try:
        reader = csv.reader(io.StringIO(payload.lstrip("\ufeff"), newline=""), strict=True)
        headers = next(reader, None)
        if not headers:
            raise ValueError("CSV payload must include a header row")
        if len(headers) > MAX_CSV_COLUMNS:
            raise ValueError("CSV payload exceeds the 256-column limit")
        if any(not header or not header.strip() for header in headers):
            raise ValueError("CSV headers must be non-empty")
        if len(set(headers)) != len(headers):
            raise ValueError("CSV headers must be unique")
        rows: list[dict[str, str]] = []
        for values in reader:
            if len(rows) >= MAX_CSV_ROWS:
                raise ValueError("CSV payload exceeds the 10000-row limit")
            if len(values) != len(headers):
                raise ValueError(f"CSV row {reader.line_num} has a different number of fields than its header")
            if any(len(value) > MAX_CSV_FIELD_CHARS for value in values):
                raise ValueError("CSV field exceeds the 65536-character limit")
            rows.append(dict(zip(headers, values)))
        return rows
    except csv.Error:
        raise ValueError("CSV payload is malformed") from None


def normalize(record: Any) -> dict[str, Any]:
    errors = validate_input(record)
    if errors:
        raise ValueError("; ".join(errors))
    check_bounds(record["payload"])
    check_serialized_size(record["payload"])
    payload = record["payload"]
    media_type = record["content_type"].split(";", 1)[0].strip().lower()
    if media_type == "text/csv":
        payload = parse_csv_payload(payload)
        check_bounds(payload)
        check_serialized_size(payload, "normalized CSV payload")
    metadata = record.get("metadata", {})
    check_bounds(metadata)
    check_serialized_size(metadata, "metadata")
    safe_payload, payload_redacted = redact(payload)
    safe_metadata, metadata_redacted = redact(metadata)
    redacted = payload_redacted or metadata_redacted
    canonical = canonical_json(safe_payload)
    digest = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
    warnings = []
    if redacted:
        warnings.append("secret-like object keys were omitted from the normalized payload")
    if record["trust"] != "verified":
        warnings.append("input trust is not verified; downstream consumers must validate for their use")
    return {
        "schema_version": "1.0",
        "input_id": record["input_id"],
        "content_type": record["content_type"],
        "origin": record["origin"],
        "trust": record["trust"],
        "normalized_payload": safe_payload,
        "payload_sha256": digest,
        "source_ref": record.get("source_ref"),
        "schema_ref": record.get("schema_ref"),
        "correlation_id": record.get("correlation_id"),
        "idempotency_key": record.get("idempotency_key"),
        "metadata": safe_metadata,
        "metadata_redacted": metadata_redacted,
        "redacted": redacted,
        "warnings": warnings,
        "result": "accepted_with_warnings" if warnings else "accepted",
        "execution": {"network_accessed": False, "mutation_enabled": False, "payload_executed": False},
    }


ALLOWED_OUTPUT_STATES = {"generated", "transformed", "partial", "failed"}
OUTPUT_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:/-]{7,199}")


def build_output(input_result: dict[str, Any], output_id: str, content_type: str,
                 payload: Any, status: str = "generated") -> dict[str, Any]:
    """Build a deterministic local output envelope; it never publishes or delivers."""
    if not isinstance(input_result, dict) or not isinstance(input_result.get("input_id"), str):
        raise ValueError("a normalized input result with input_id is required")
    if not isinstance(output_id, str) or not OUTPUT_ID.fullmatch(output_id):
        raise ValueError("output_id must be a safe 8-200 character identifier")
    if not isinstance(content_type, str) or not content_type.strip() or len(content_type) > 160:
        raise ValueError("content_type must be a non-empty string of at most 160 characters")
    if not isinstance(status, str) or status not in ALLOWED_OUTPUT_STATES:
        raise ValueError("offline output status must be generated, transformed, partial, or failed")
    check_bounds(payload)
    check_serialized_size(payload)
    safe_payload, redacted = redact(payload)
    digest = hashlib.sha256(canonical_json(safe_payload).encode("utf-8")).hexdigest()
    warnings = []
    if redacted:
        warnings.append("secret-like object keys were omitted from the output payload")
    if input_result.get("trust") != "verified":
        warnings.append("source input was not independently verified")
    return {
        "schema_version": "1.0",
        "output_id": output_id,
        "content_type": content_type,
        "status": status,
        "payload": safe_payload,
        "payload_sha256": digest,
        "input_refs": [input_result["input_id"]],
        "correlation_id": input_result.get("correlation_id"),
        "idempotency_key": input_result.get("idempotency_key"),
        "warnings": warnings,
        "delivery": {"attempted": False, "delivered": False, "receipt_ref": None},
        "execution": {
            "network_accessed": False,
            "external_delivery": False,
            "mutation_enabled": False,
            "payload_executed": False
        }
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", help="Path to an AFPIO JSON input envelope")
    parser.add_argument("--output", help="Write the normalized result or output envelope to this path")
    parser.add_argument("--emit-output", action="store_true",
                        help="Wrap the normalized payload in a generated output envelope")
    parser.add_argument("--output-id", help="Stable output ID (required with --emit-output)")
    parser.add_argument("--output-content-type", default="application/json",
                        help="Output media type (default: application/json)")
    args = parser.parse_args()
    try:
        source = Path(args.input)
        if source.stat().st_size > MAX_INPUT_BYTES:
            raise ValueError("input file exceeds the 1 MB limit")
        record = json.loads(source.read_text(encoding="utf-8"))
        result = normalize(record)
        if args.emit_output:
            if not args.output_id:
                raise ValueError("--output-id is required with --emit-output")
            result = build_output(result, args.output_id, args.output_content_type,
                                  result["normalized_payload"])
        rendered = json.dumps(result, indent=2, sort_keys=True, ensure_ascii=False) + "\n"
        if args.output:
            Path(args.output).write_text(rendered, encoding="utf-8")
        else:
            sys.stdout.write(rendered)
    except (OSError, UnicodeError, json.JSONDecodeError, ValueError) as exc:
        print(f"afpio: rejected: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
