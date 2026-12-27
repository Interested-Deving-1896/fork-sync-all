#!/usr/bin/env python3
"""Classify branch conflict evidence and emit deterministic, read-only resolution plans."""
from __future__ import annotations
import argparse
import json
import re
import sys
from pathlib import PurePosixPath
from typing import Any

class ConflictError(ValueError):
    """Malformed, incomplete, or unsafe conflict evidence."""

_SHA = re.compile(r"^(?:[0-9a-fA-F]{40}|[0-9a-fA-F]{64})$")
_KINDS = {"content", "add_add", "modify_delete", "rename_rename", "rename_delete",
          "binary", "submodule", "mode", "directory_file", "unknown"}
_OPERATIONS = {"merge", "rebase", "cherry_pick", "unknown"}

def _text(value: Any, field: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ConflictError(f"{field} must be a non-empty string")
    return value

def _sha(value: Any, field: str) -> str:
    if not isinstance(value, str) or not _SHA.fullmatch(value):
        raise ConflictError(f"{field} must be a full 40- or 64-character hexadecimal SHA")
    return value.lower()

def _path(value: Any, field: str) -> str:
    path = _text(value, field)
    if path.startswith("/") or chr(92) in path or any(ord(c) < 32 or ord(c) == 127 for c in path):
        raise ConflictError(f"{field} contains an absolute path, backslash, or control character")
    if any(part in ("", ".", "..") for part in path.split("/")) or PurePosixPath(path).is_absolute():
        raise ConflictError(f"{field} contains an unsafe path component")
    return path

def build_plan(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict) or type(value.get("schema_version")) is not int or value["schema_version"] != 1:
        raise ConflictError("input must be an object with schema_version 1")
    provider = _text(value.get("provider"), "provider").lower()
    if provider not in {"github", "gitlab", "gerrit", "local"}:
        raise ConflictError("provider must be github, gitlab, gerrit, or local")
    repository = _text(value.get("repository"), "repository")
    if "/" not in repository:
        raise ConflictError("repository must be owner/name or namespace/project")
    base_ref = _text(value.get("base_ref"), "base_ref")
    head_ref = _text(value.get("head_ref"), "head_ref")
    base_sha = _sha(value.get("base_sha"), "base_sha")
    head_sha = _sha(value.get("head_sha"), "head_sha")
    merge_base = _sha(value.get("merge_base_sha"), "merge_base_sha")
    operation = value.get("operation")
    if not isinstance(operation, str) or operation not in _OPERATIONS:
        raise ConflictError("operation is not recognized")
    complete = value.get("complete")
    if not isinstance(complete, bool):
        raise ConflictError("complete must be a boolean")
    raw = value.get("conflicts")
    if not isinstance(raw, list):
        raise ConflictError("conflicts must be an array")
    seen: set[str] = set()
    entries: list[dict[str, Any]] = []
    for i, item in enumerate(raw):
        if not isinstance(item, dict):
            raise ConflictError(f"conflicts[{i}] must be an object")
        path = _path(item.get("path"), f"conflicts[{i}].path")
        if path in seen:
            raise ConflictError(f"duplicate conflict path: {path}")
        seen.add(path)
        kind = item.get("kind")
        if not isinstance(kind, str) or kind not in _KINDS:
            raise ConflictError(f"conflicts[{i}].kind is not recognized")
        stages = item.get("stages")
        if not isinstance(stages, list) or any(not isinstance(x, str) or x not in {"base", "ours", "theirs"} for x in stages):
            raise ConflictError(f"conflicts[{i}].stages must contain only base/ours/theirs")
        if len(set(stages)) != len(stages):
            raise ConflictError(f"conflicts[{i}].stages contains duplicates")
        if kind == "unknown" or kind in {"binary", "submodule", "directory_file", "rename_rename", "rename_delete"}:
            disposition = "manual_review"
            reason = "conflict kind requires human interpretation; no content is modified"
        elif set(stages) != {"ours", "theirs"}:
            disposition = "manual_review"
            reason = "stage evidence is incomplete or does not identify both sides"
        else:
            disposition = "manual_resolution_candidate"
            reason = "both sides are identified; semantic resolution is still required"
        entry = {"path": path, "kind": kind, "stages": sorted(stages),
                 "disposition": disposition, "reason": reason}
        if item.get("previous_path") is not None:
            entry["previous_path"] = _path(item["previous_path"], f"conflicts[{i}].previous_path")
        entries.append(entry)
    entries.sort(key=lambda x: (x["path"], x["kind"]))
    if not complete:
        status = "incomplete"
        summary = "Conflict inventory is incomplete; no resolution decision is safe."
    elif not entries:
        status = "no_conflicts"
        summary = "No conflicts were reported in the complete, revision-pinned inventory."
    else:
        status = "review_required"
        summary = "Conflicts were classified; every resolution requires review and remains unapplied."
    return {
        "schema_version": 1, "engine": "agnostic-branch-conflict-management",
        "provider": provider, "repository": repository,
        "base_ref": base_ref, "head_ref": head_ref,
        "base_sha": base_sha, "head_sha": head_sha, "merge_base_sha": merge_base,
        "operation": operation, "complete": complete, "status": status,
        "conflict_count": len(entries), "conflicts": entries,
        "read_only": True, "resolution_applied": False,
        "force_push": False, "branch_update": False, "merge": False, "rebase": False,
        "execution": "none",
        "summary": summary,
    }

def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", required=True, help="revision-pinned conflict evidence JSON")
    args = parser.parse_args()
    try:
        with open(args.input, encoding="utf-8") as handle:
            value = json.load(handle)
        report = build_plan(value)
    except (OSError, json.JSONDecodeError, ConflictError) as exc:
        print(f"branch-conflict-engine: {exc}", file=sys.stderr)
        return 2
    sys.stdout.write(json.dumps(report, indent=2, sort_keys=True) + "\n")
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
