#!/usr/bin/env python3
"""Offline, read-only validation and comparison for FSA Main Tree snapshots."""
from __future__ import annotations
import argparse, json, re, sys
from pathlib import PurePosixPath
from typing import Any

SHA_RE = re.compile(r"^[0-9a-fA-F]{40,64}$")
MODES = {"100644", "100755", "120000", "160000", "040000"}
OWNERSHIP = {"canonical", "fsa_managed", "fsa_mirrored", "fsa_imported", "fsa_template_consumer", "generated", "vendored", "project_owned", "excluded", "unknown"}

def load(path: str) -> dict[str, Any]:
    with open(path, encoding="utf-8") as stream:
        value = json.load(stream)
    if not isinstance(value, dict):
        raise ValueError("snapshot root must be an object")
    return value

def validate(snapshot: dict[str, Any]) -> list[str]:
    errors: list[str] = []
    for field in ("provider", "ref", "observed_at"):
        if not isinstance(snapshot.get(field), str) or not snapshot[field]:
            errors.append(f"{field}: required non-empty string")
    if snapshot.get("schema_version") != "1.0.0":
        errors.append("schema_version: expected 1.0.0")
    repo = snapshot.get("repository")
    if not isinstance(repo, dict) or any(not isinstance(repo.get(k), str) or not repo[k] for k in ("id", "full_name", "default_branch")):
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
        if not isinstance(coverage.get("scanned_entries"), int) or coverage["scanned_entries"] < 0:
            errors.append("coverage.scanned_entries: expected non-negative integer")
        if not isinstance(coverage.get("unavailable_paths"), list):
            errors.append("coverage.unavailable_paths: expected array")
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
        if not isinstance(path, str) or not path or path.startswith("/") or "\\" in path:
            errors.append(f"{prefix}.path: expected a non-empty relative POSIX path")
        else:
            if any(part in (".", "..", "") for part in PurePosixPath(path).parts):
                errors.append(f"{prefix}.path: dot segments are not allowed")
            folded = path.casefold()
            if folded in seen:
                errors.append(f"{prefix}.path: case-fold collision with {seen[folded]}")
            else:
                seen[folded] = path
        if entry.get("mode") not in MODES:
            errors.append(f"{prefix}.mode: unsupported Git mode")
        if entry.get("type") not in ("blob", "tree", "commit"):
            errors.append(f"{prefix}.type: unsupported Git object type")
        if not isinstance(entry.get("sha"), str) or not SHA_RE.fullmatch(entry["sha"]):
            errors.append(f"{prefix}.sha: expected a 40- or 64-character hexadecimal object id")
        owner = entry.get("ownership")
        if not isinstance(owner, dict) or owner.get("class") not in OWNERSHIP or not isinstance(owner.get("evidence"), list):
            errors.append(f"{prefix}.ownership: class and evidence are required")
    if isinstance(coverage, dict):
        if coverage.get("complete") is False and not coverage.get("unavailable_paths"):
            errors.append("coverage: incomplete scans must enumerate unavailable_paths")
        if coverage.get("scanned_entries") != len(entries):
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
        if any(before.get(k) != after.get(k) for k in ("mode", "type", "sha", "ownership")):
            changed.append({"path": path, "before": before, "after": after})
    same_identity = left["provider"] == right["provider"] and left["repository"].get("id") == right["repository"].get("id")
    complete = left["coverage"]["complete"] and right["coverage"]["complete"]
    return {"schema_version":"1.0.0","comparison":{"same_repository_identity":same_identity,"left_commit_sha":left["commit_sha"],"right_commit_sha":right["commit_sha"],"left_tree_sha":left["tree_sha"],"right_tree_sha":right["tree_sha"]},"coverage_complete":complete,"status":"unknown" if not same_identity or not complete else ("clean" if not added and not removed and not changed else "drift"),"added":added,"removed":removed,"changed":changed}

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
        print(json.dumps({"error":str(exc)}, sort_keys=True), file=sys.stderr)
        return 2

if __name__ == "__main__":
    raise SystemExit(main())
