#!/usr/bin/env python3
"""Deterministic, offline context-bundle validator and compactor.

This tool never contacts an agent, model provider, memory service, or remote store.
It is deliberately a local data transformer, not an authority or execution engine.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

SCHEMA_VERSION = "1.0"
WORK_STATES = {
    "proposed", "accepted", "planned", "started", "partially_implemented",
    "implemented", "tested", "integrated", "activated", "verified", "blocked",
    "deferred", "failed", "unknown", "stale",
}
SECRET_PATTERNS = (
    re.compile(r"(?i)\bBearer\s+[A-Za-z0-9._~+/=-]{8,}"),
    re.compile(r"\bgh[pousr]_[A-Za-z0-9]{20,}\b"),
    re.compile(r"\bgithub_pat_[A-Za-z0-9_]{20,}\b"),
    re.compile(r"\bglpat-[A-Za-z0-9_-]{12,}\b"),
    re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
    re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----"),
    re.compile(r"(?i)(?:https?://)[^/\s:@]+:[^/\s@]+@"),
    re.compile(r"(?i)[?&](?:access_token|api_key|token|password|secret)=[^&\s]+"),
    re.compile(r"(?i)\b(?:authorization|proxy-authorization|set-cookie)\s*:\s*\S+"),
)
SENSITIVE_KEY = re.compile(
    r"(?i)(?:^|_)(?:access_?token|refresh_?token|id_?token|bearer_?token|token|"
    r"api_?key|password|passwd|secret|private_?key|client_?secret|"
    r"authorization|cookie|credential(?:_value)?)(?:$|_)"
)


def canonical_bytes(value: Any) -> bytes:
    return json.dumps(value, ensure_ascii=False, sort_keys=True,
                      separators=(",", ":"), allow_nan=False).encode("utf-8")


def digest_bundle(bundle: dict[str, Any]) -> str:
    unsigned = dict(bundle)
    unsigned.pop("content_digest", None)
    return "sha256:" + hashlib.sha256(canonical_bytes(unsigned)).hexdigest()


def _scan(value: Any, path: str = "$") -> None:
    if isinstance(value, dict):
        for key, child in value.items():
            if SENSITIVE_KEY.search(str(key)) and child not in (None, "", [], {}):
                raise ValueError(f"sensitive field is not permitted at {path}.{key}")
            _scan(child, f"{path}.{key}")
    elif isinstance(value, list):
        for index, child in enumerate(value):
            _scan(child, f"{path}[{index}]")
    elif isinstance(value, str):
        for pattern in SECRET_PATTERNS:
            if pattern.search(value):
                raise ValueError(f"credential-like material detected at {path}")


def validate_bundle(bundle: Any, verify_digest: bool = True) -> dict[str, Any]:
    if not isinstance(bundle, dict):
        raise ValueError("bundle must be a JSON object")
    required = {
        "schema_version", "context_id", "task_id", "scope", "owner",
        "created_at", "goal", "constraints", "approvals", "decisions",
        "unresolved", "records",
    }
    missing = sorted(required - set(bundle))
    if missing:
        raise ValueError("missing required fields: " + ", ".join(missing))
    if bundle["schema_version"] != SCHEMA_VERSION:
        raise ValueError(f"unsupported schema_version: {bundle['schema_version']!r}")
    for field in ("context_id", "task_id", "scope", "owner", "created_at", "goal"):
        if not isinstance(bundle[field], str) or not bundle[field].strip():
            raise ValueError(f"{field} must be a non-empty string")
    try:
        stamp = datetime.fromisoformat(bundle["created_at"].replace("Z", "+00:00"))
        if stamp.tzinfo is None:
            raise ValueError
    except (TypeError, ValueError):
        raise ValueError("created_at must be an offset-aware ISO-8601 timestamp") from None
    for field in ("constraints", "approvals", "decisions", "unresolved", "records"):
        if not isinstance(bundle[field], list):
            raise ValueError(f"{field} must be an array")
    seen: set[str] = set()
    for index, record in enumerate(bundle["records"]):
        if not isinstance(record, dict):
            raise ValueError(f"records[{index}] must be an object")
        for field in ("id", "kind", "text", "state", "priority", "critical"):
            if field not in record:
                raise ValueError(f"records[{index}].{field} is required")
        rid = record["id"]
        if not isinstance(rid, str) or not rid.strip() or rid in seen:
            raise ValueError(f"records[{index}].id must be unique and non-empty")
        seen.add(rid)
        if record["state"] not in WORK_STATES:
            raise ValueError(f"records[{index}].state is unsupported")
        if not isinstance(record["text"], str):
            raise ValueError(f"records[{index}].text must be a string")
        if not isinstance(record["priority"], int) or not 0 <= record["priority"] <= 100:
            raise ValueError(f"records[{index}].priority must be an integer from 0 to 100")
        if not isinstance(record["critical"], bool):
            raise ValueError(f"records[{index}].critical must be boolean")
        if not isinstance(record.get("source_refs", []), list):
            raise ValueError(f"records[{index}].source_refs must be an array")
        if not isinstance(record.get("provenance", {}), dict):
            raise ValueError(f"records[{index}].provenance must be an object")
    _scan(bundle)
    if verify_digest and bundle.get("content_digest"):
        actual = digest_bundle(bundle)
        if bundle["content_digest"] != actual:
            raise ValueError("content_digest does not match canonical bundle content")
    return bundle


def compact_bundle(bundle: dict[str, Any], max_chars: int) -> dict[str, Any]:
    if not isinstance(max_chars, int) or max_chars < 256:
        raise ValueError("max_chars must be an integer >= 256")
    validate_bundle(bundle)
    result = json.loads(json.dumps(bundle))
    original = list(result["records"])
    protected = [r for r in original if r["critical"]]
    optional = [r for r in original if not r["critical"]]
    optional.sort(key=lambda r: (-r["priority"], r["id"]))
    omitted_ids = {r["id"] for r in original if not r["critical"]}
    kept: list[dict[str, Any]] = list(protected)

    def candidate_size(records: list[dict[str, Any]], omitted: set[str]) -> int:
        candidate = dict(result)
        candidate["records"] = records
        candidate.pop("content_digest", None)
        candidate["compaction"] = {
            "algorithm": "priority-critical-v1",
            "max_chars": max_chars,
            "input_record_count": len(original),
            "retained_record_count": len(records),
            "omitted_record_ids": sorted(omitted),
            "lossy": bool(omitted),
            "omission_reason": "budget_limit" if omitted else None,
            # Use the source bundle timestamp to keep compaction reproducible.
            "created_at": result["created_at"],
        }
        # Reserve the exact digest field length during budget calculations.
        candidate["content_digest"] = "sha256:" + ("0" * 64)
        return len(canonical_bytes(candidate))

    if candidate_size(protected, omitted_ids) > max_chars:
        raise ValueError("critical context exceeds max_chars; refusing lossy compaction")
    for record in optional:
        trial = kept + [record]
        remaining = omitted_ids - {record["id"]}
        if candidate_size(trial, remaining) <= max_chars:
            kept.append(record)
            omitted_ids = remaining
    kept.sort(key=lambda r: r["id"])
    result["records"] = kept
    result["compaction"] = {
        "algorithm": "priority-critical-v1",
        "max_chars": max_chars,
        "input_record_count": len(original),
        "retained_record_count": len(kept),
        "omitted_record_ids": sorted(omitted_ids),
        "lossy": bool(omitted_ids),
        "omission_reason": "budget_limit" if omitted_ids else None,
        "created_at": result["created_at"],
    }
    result.pop("content_digest", None)
    result["content_digest"] = digest_bundle(result)
    validate_bundle(result)
    if len(canonical_bytes(result)) > max_chars:
        raise ValueError("compaction metadata exceeds max_chars; no output emitted")
    return result

def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--max-chars", type=int,
                        help="compact to a deterministic serialized character budget")
    parser.add_argument("--print-digest", action="store_true")
    args = parser.parse_args()
    try:
        source = json.loads(args.input.read_text(encoding="utf-8"))
        validate_bundle(source)
        result = compact_bundle(source, args.max_chars) if args.max_chars else source
        if not result.get("content_digest"):
            result["content_digest"] = digest_bundle(result)
        validate_bundle(result)
        rendered = json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
        if args.output:
            args.output.write_text(rendered, encoding="utf-8")
        else:
            sys.stdout.write(rendered)
        if args.print_digest:
            print(result["content_digest"], file=sys.stderr)
        return 0
    except (OSError, json.JSONDecodeError, ValueError) as exc:
        print(f"context-continuity: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
