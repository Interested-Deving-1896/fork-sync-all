#!/usr/bin/env python3
"""Normalize provider-neutral change evidence and detect batch path conflicts.

Input is a JSON array of evidence records. Output is deterministic JSON. This
module is offline: it does not call providers, infer approvals, or mutate repos.
"""
from __future__ import annotations
import argparse
import json
import posixpath
import sys
from pathlib import PurePosixPath
from typing import Any


class EvidenceError(ValueError):
    pass


def normalize_path(value: Any) -> str:
    if not isinstance(value, str) or not value.strip():
        raise EvidenceError("path must be a non-empty string")
    raw = value.strip()
    if "\\" in raw or raw.startswith("/") or raw.startswith("~"):
        raise EvidenceError("path must be a relative POSIX repository path")
    normalized = posixpath.normpath(raw)
    if normalized in {".", ".."} or normalized.startswith("../"):
        raise EvidenceError("path escapes repository root")
    if any(part in {"", ".", ".."} for part in PurePosixPath(normalized).parts):
        raise EvidenceError("path is not canonical")
    return normalized


def _path_set(record: dict[str, Any]) -> list[str]:
    paths = record.get("paths")
    if not isinstance(paths, list) or not paths:
        raise EvidenceError("paths must be a non-empty array")
    previous = record.get("previous_paths", [])
    if not isinstance(previous, list):
        raise EvidenceError("previous_paths must be an array")
    return sorted(set(normalize_path(p) for p in paths + previous))


def _overlap(a: str, b: str) -> bool:
    return a == b or a.startswith(b.rstrip("/") + "/") or b.startswith(a.rstrip("/") + "/")


def normalize_batch(records: Any) -> dict[str, Any]:
    if not isinstance(records, list):
        raise EvidenceError("evidence root must be an array")
    normalized: list[dict[str, Any]] = []
    seen: dict[str, dict[str, Any]] = {}
    for index, record in enumerate(records):
        if not isinstance(record, dict):
            raise EvidenceError(f"records[{index}] must be an object")
        required = ("change_id", "origin_overlay", "revision", "classification")
        for field in required:
            if not isinstance(record.get(field), str) or not record[field].strip():
                raise EvidenceError(f"records[{index}].{field} must be a non-empty string")
        change_id = record["change_id"].strip()
        paths = _path_set(record)
        item = dict(record)
        item["change_id"] = change_id
        item["paths"] = paths
        item.pop("previous_paths", None)
        if change_id in seen:
            prior = seen[change_id]
            if prior != item:
                raise EvidenceError(f"duplicate change_id has inconsistent evidence: {change_id}")
            continue
        seen[change_id] = item
        normalized.append(item)

    normalized.sort(key=lambda x: x["change_id"])
    conflicts: dict[str, set[str]] = {x["change_id"]: set() for x in normalized}
    for i, left in enumerate(normalized):
        for right in normalized[i + 1:]:
            overlaps = sorted(
                f"{a} <> {b}"
                for a in left["paths"] for b in right["paths"]
                if _overlap(a, b)
            )
            if overlaps:
                conflicts[left["change_id"]].add(right["change_id"])
                conflicts[right["change_id"]].add(left["change_id"])

    output = []
    for item in normalized:
        peers = sorted(conflicts[item["change_id"]])
        ready = dict(item)
        # Conflict is derived from the whole batch, never trusted from input.
        ready["conflict"] = bool(peers)
        ready["conflict_with"] = peers
        output.append(ready)
    return {
        "schema_version": 1,
        "status": "conflicts_detected" if any(conflicts.values()) else "normalized",
        "record_count": len(output),
        "records": output,
        "execution": "none",
        "repository_mutation": False,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("evidence", help="JSON file containing an array of evidence records")
    args = parser.parse_args()
    try:
        result = normalize_batch(json.loads(open(args.evidence, encoding="utf-8").read()))
    except (OSError, json.JSONDecodeError, EvidenceError) as exc:
        print(json.dumps({"status": "invalid", "error": str(exc)}, indent=2))
        return 2
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
