#!/usr/bin/env python3
"""Offline, read-only validation and comparison for FSA Main Tree snapshots."""
from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import datetime
from typing import Any

SHA_RE = re.compile(r"^[0-9a-fA-F]{40,64}$")
MODES = {"100644", "100755", "120000", "160000", "040000"}
MODE_TYPES = {"100644": "blob", "100755": "blob", "120000": "blob", "160000": "commit", "040000": "tree"}
OWNERSHIP = {
    "canonical", "fsa_managed", "fsa_mirrored", "fsa_imported",
    "fsa_template_consumer", "generated", "vendored", "project_owned",
    "excluded", "unknown",
}
KNOWN_OWNERSHIP = OWNERSHIP - {"unknown"}


def load(path: str) -> dict[str, Any]:
    with open(path, encoding="utf-8") as stream:
        value = json.load(stream)
    if not isinstance(value, dict):
        raise ValueError("snapshot root must be an object")
    return value


def _valid_path(path: Any) -> bool:
    if not isinstance(path, str) or not path or path.startswith("/") or "\\" in path:
        return False
    if path.endswith("/") or any(ord(char) < 32 or ord(char) == 127 for char in path):
        return False
    return all(part not in ("", ".", "..") for part in path.split("/"))


def validate(snapshot: dict[str, Any]) -> list[str]:
    errors: list[str] = []
    for field in ("provider", "ref", "observed_at"):
        if not isinstance(snapshot.get(field), str) or not snapshot[field]:
            errors.append(f"{field}: required non-empty string")
    if snapshot.get("schema_version") != "1.1.0":
        errors.append("schema_version: expected 1.1.0")
    observed_at = snapshot.get("observed_at")
    try:
        if not isinstance(observed_at, str):
            raise ValueError("not a string")
        parsed_time = datetime.fromisoformat(observed_at.replace("Z", "+00:00"))
        if parsed_time.tzinfo is None:
            raise ValueError("timezone is required")
    except ValueError:
        errors.append("observed_at: expected an ISO 8601 date-time with timezone")
    repo = snapshot.get("repository")
    if not isinstance(repo, dict) or any(
        not isinstance(repo.get(key), str) or not repo[key]
        for key in ("id", "full_name", "default_branch")
    ):
        errors.append("repository: id, full_name and default_branch are required")
    for field in ("commit_sha", "tree_sha"):
        if not isinstance(snapshot.get(field), str) or not SHA_RE.fullmatch(snapshot[field]):
            errors.append(f"{field}: expected a 40- or 64-character hexadecimal object id")

    coverage = snapshot.get("coverage")
    if not isinstance(coverage, dict):
        errors.append("coverage: required object")
    else:
        if not isinstance(coverage.get("complete"), bool):
            errors.append("coverage.complete: expected boolean")
        scanned = coverage.get("scanned_entries")
        if isinstance(scanned, bool) or not isinstance(scanned, int) or scanned < 0:
            errors.append("coverage.scanned_entries: expected non-negative integer")
        unavailable = coverage.get("unavailable_paths")
        if not isinstance(unavailable, list) or any(not isinstance(path, str) or not path for path in unavailable):
            errors.append("coverage.unavailable_paths: expected an array of non-empty strings")
        elif coverage.get("complete") is True and unavailable:
            errors.append("coverage: complete scans cannot contain unavailable_paths")

    entries = snapshot.get("entries")
    if not isinstance(entries, list):
        errors.append("entries: expected array")
        return errors

    seen: dict[str, str] = {}
    for index, entry in enumerate(entries):
        prefix = f"entries[{index}]"
        if not isinstance(entry, dict):
            errors.append(f"{prefix}: expected object")
            continue
        path = entry.get("path")
        if not _valid_path(path):
            errors.append(f"{prefix}.path: expected a normalized relative POSIX path without empty or dot segments")
        else:
            folded = path.casefold()
            if folded in seen:
                errors.append(f"{prefix}.path: case-fold collision with {seen[folded]}")
            else:
                seen[folded] = path

        mode, object_type = entry.get("mode"), entry.get("type")
        if not isinstance(mode, str) or mode not in MODES:
            errors.append(f"{prefix}.mode: unsupported Git mode")
        elif object_type != MODE_TYPES[mode]:
            errors.append(f"{prefix}.type: Git mode {mode} requires object type {MODE_TYPES[mode]}")
        if object_type not in ("blob", "tree", "commit"):
            errors.append(f"{prefix}.type: unsupported Git object type")
        if not isinstance(entry.get("sha"), str) or not SHA_RE.fullmatch(entry["sha"]):
            errors.append(f"{prefix}.sha: expected a 40- or 64-character hexadecimal object id")

        owner = entry.get("ownership")
        classifications = owner.get("classifications") if isinstance(owner, dict) else None
        if not isinstance(classifications, list) or not classifications:
            errors.append(f"{prefix}.ownership.classifications: expected a non-empty array")
            continue
        classes: list[str] = []
        for class_index, record in enumerate(classifications):
            item_prefix = f"{prefix}.ownership.classifications[{class_index}]"
            if not isinstance(record, dict):
                errors.append(f"{item_prefix}: expected object")
                continue
            category = record.get("class")
            evidence = record.get("evidence")
            confidence = record.get("confidence")
            if not isinstance(category, str) or category not in OWNERSHIP:
                errors.append(f"{item_prefix}.class: unsupported ownership class")
                continue
            classes.append(category)
            if not isinstance(evidence, list) or any(not isinstance(item, str) or not item for item in evidence):
                errors.append(f"{item_prefix}.evidence: expected an array of non-empty strings")
                continue
            if category == "unknown":
                if evidence or confidence != "unknown":
                    errors.append(f"{item_prefix}: unknown must be the sole classification with empty evidence and unknown confidence")
            elif not evidence or confidence not in ("high", "medium", "low"):
                errors.append(f"{item_prefix}: known classifications require evidence and high, medium or low confidence")
        if len(classes) != len(set(classes)):
            errors.append(f"{prefix}.ownership.classifications: duplicate classes are not allowed")
        if classes != sorted(classes):
            errors.append(f"{prefix}.ownership.classifications: records must be sorted by class for deterministic snapshots")
        if "unknown" in classes and len(classes) != 1:
            errors.append(f"{prefix}.ownership.classifications: unknown cannot overlap a known classification")

    valid_entries = {
        entry["path"]: entry for entry in entries
        if isinstance(entry, dict) and _valid_path(entry.get("path"))
    }
    for path in valid_entries:
        parts = path.split("/")
        for end in range(1, len(parts)):
            parent = "/".join(parts[:end])
            parent_entry = valid_entries.get(parent)
            if parent_entry is not None and parent_entry.get("mode") != "040000":
                errors.append(f"path hierarchy collision: {parent} is not a tree but is a parent of {path}")
                break

    if isinstance(coverage, dict):
        if coverage.get("complete") is False and not coverage.get("unavailable_paths"):
            errors.append("coverage: incomplete scans must enumerate unavailable_paths")
        count = coverage.get("scanned_entries")
        if isinstance(count, int) and not isinstance(count, bool) and count != len(entries):
            errors.append("coverage.scanned_entries: must equal the number of recorded entries")
    return errors


def compare(left: dict[str, Any], right: dict[str, Any]) -> dict[str, Any]:
    errors = validate(left) + validate(right)
    if errors:
        raise ValueError("invalid snapshot(s): " + "; ".join(errors))
    left_entries = {item["path"]: item for item in left["entries"]}
    right_entries = {item["path"]: item for item in right["entries"]}
    added = sorted(right_entries.keys() - left_entries.keys())
    removed = sorted(left_entries.keys() - right_entries.keys())
    changed = []
    for path in sorted(left_entries.keys() & right_entries.keys()):
        before, after = left_entries[path], right_entries[path]
        if any(before.get(key) != after.get(key) for key in ("mode", "type", "sha", "ownership")):
            changed.append({"path": path, "before": before, "after": after})
    same_identity = left["provider"] == right["provider"] and left["repository"].get("id") == right["repository"].get("id")
    complete = left["coverage"]["complete"] and right["coverage"]["complete"]
    status = "unknown" if not same_identity or not complete else ("clean" if not added and not removed and not changed else "drift")
    return {
        "schema_version": "1.1.0",
        "comparison": {
            "same_repository_identity": same_identity,
            "left_commit_sha": left["commit_sha"], "right_commit_sha": right["commit_sha"],
            "left_tree_sha": left["tree_sha"], "right_tree_sha": right["tree_sha"],
        },
        "coverage_complete": complete, "status": status,
        "added": added, "removed": removed, "changed": changed,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    check = sub.add_parser("validate"); check.add_argument("snapshot")
    diff = sub.add_parser("compare"); diff.add_argument("left"); diff.add_argument("right")
    args = parser.parse_args()
    try:
        if args.command == "validate":
            errors = validate(load(args.snapshot)); result = {"valid": not errors, "errors": errors}
        else:
            result = compare(load(args.left), load(args.right))
        print(json.dumps(result, sort_keys=True, separators=(",", ":")))
        return 0 if result.get("valid", result.get("status") != "unknown") else 2
    except (OSError, json.JSONDecodeError, ValueError) as exc:
        print(json.dumps({"error": str(exc)}, sort_keys=True), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
