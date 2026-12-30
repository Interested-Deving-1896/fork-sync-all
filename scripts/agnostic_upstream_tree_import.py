#!/usr/bin/env python3
"""Build a deterministic, read-only upstream-to-downstream import plan.

This tool consumes an explicit projection of immutable Main Tree snapshots. It
never fetches repositories, checks out or executes source code, or writes to a
provider. It emits a review artifact only; an "import" disposition is not
authorization to stage or merge changes.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path
from typing import Any

INPUT_SCHEMA = "fsa-upstream-tree-import-input/v1"
PLAN_SCHEMA = "fsa-upstream-tree-import-plan/v1"
SHA_RE = re.compile(r"^(?:[0-9a-f]{40}|[0-9a-f]{64})$")
DISPOSITIONS = {"import", "adapt", "already-present", "conflict", "defer", "reject"}
PROVENANCE = {"verified", "unknown", "blocked"}
LICENSE = {"compatible", "unknown", "incompatible"}
SECURITY = {"clear", "unknown", "blocked"}


class InputError(ValueError):
    """Raised when input identity, coverage, or evidence is invalid."""


def _canonical(value: Any) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def _require_text(value: Any, label: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise InputError(f"{label} must be a non-empty string")
    return value


def _validate_snapshot(snapshot: Any, label: str) -> dict[str, Any]:
    if not isinstance(snapshot, dict):
        raise InputError(f"{label} must be an object")
    for field in ("provider", "repository", "repository_id", "ref", "commit_sha", "tree_sha", "observed_at"):
        _require_text(snapshot.get(field), f"{label}.{field}")
    for field in ("commit_sha", "tree_sha"):
        if not SHA_RE.fullmatch(snapshot[field]):
            raise InputError(f"{label}.{field} must be a full 40- or 64-character lowercase Git object SHA")
    return snapshot


def _validate_entries(entries: Any, label: str) -> dict[str, dict[str, Any]]:
    if not isinstance(entries, list):
        raise InputError(f"{label} must be an array")
    result: dict[str, dict[str, Any]] = {}
    for index, item in enumerate(entries):
        prefix = f"{label}[{index}]"
        if not isinstance(item, dict):
            raise InputError(f"{prefix} must be an object")
        path = _require_text(item.get("path"), f"{prefix}.path")
        if path.startswith("/") or "\\" in path or any(part in {"", ".", ".."} for part in path.split("/")):
            raise InputError(f"{prefix}.path is not a normalized repository-relative path")
        if path in result:
            raise InputError(f"{label} contains duplicate path: {path}")
        mode = _require_text(item.get("mode"), f"{prefix}.mode")
        if mode not in {"100644", "100755", "120000", "160000"}:
            raise InputError(f"{prefix}.mode has unsupported Git mode: {mode}")
        blob_sha = _require_text(item.get("blob_sha"), f"{prefix}.blob_sha")
        if not SHA_RE.fullmatch(blob_sha):
            raise InputError(f"{prefix}.blob_sha must be a full 40- or 64-character lowercase Git object SHA")
        size = item.get("size")
        if size is not None and (not isinstance(size, int) or isinstance(size, bool) or size < 0):
            raise InputError(f"{prefix}.size must be a non-negative integer or null")
        provenance = item.get("provenance", "unknown")
        license_status = item.get("license", "unknown")
        security = item.get("security", "unknown")
        if provenance not in PROVENANCE or license_status not in LICENSE or security not in SECURITY:
            raise InputError(f"{prefix} has an unsupported provenance/license/security state")
        result[path] = {
            "path": path, "mode": mode, "blob_sha": blob_sha, "size": size,
            "provenance": provenance, "license": license_status, "security": security,
        }
    folded: dict[str, str] = {}
    for path in result:
        key = path.casefold()
        if key in folded and folded[key] != path:
            raise InputError(f"{label} contains case-folding path collision: {folded[key]} and {path}")
        folded[key] = path
        parent = path.rpartition("/")[0]
        while parent:
            if parent in result:
                raise InputError(f"{label} contains file/directory path collision: {parent} and {path}")
            parent = parent.rpartition("/")[0]
    return result


def build_plan(data: Any) -> dict[str, Any]:
    if not isinstance(data, dict) or data.get("schema_version") != INPUT_SCHEMA:
        raise InputError(f"input schema_version must be {INPUT_SCHEMA}")
    source = _validate_snapshot(data.get("source"), "source")
    target = _validate_snapshot(data.get("target"), "target")
    coverage = data.get("coverage")
    if not isinstance(coverage, dict) or not isinstance(coverage.get("complete"), bool):
        raise InputError("coverage.complete must be a boolean")
    if source["provider"] != target["provider"] and not data.get("cross_provider_relationship"):
        raise InputError("cross-provider comparison requires an explicit cross_provider_relationship")
    source_entries = _validate_entries(data.get("source_entries"), "source_entries")
    target_entries = _validate_entries(data.get("target_entries"), "target_entries")
    for source_path in source_entries:
        for target_path in target_entries:
            source_key = source_path.casefold()
            target_key = target_path.casefold()
            if source_key == target_key and source_path != target_path:
                raise InputError(f"source/target case-folding path collision: {source_path} and {target_path}")
            if source_key != target_key and (
                source_key.startswith(target_key + "/") or target_key.startswith(source_key + "/")
            ):
                raise InputError(f"source/target file-directory path collision: {source_path} and {target_path}")
    decisions = data.get("decisions", {})
    if not isinstance(decisions, dict):
        raise InputError("decisions must be an object keyed by source path")
    unknown_decisions = sorted(set(decisions) - (set(source_entries) | set(target_entries)))
    if unknown_decisions:
        raise InputError(f"decisions reference unknown paths: {unknown_decisions}")

    changes = []
    blockers = []
    for path in sorted(set(source_entries) | set(target_entries)):
        src = source_entries.get(path)
        dst = target_entries.get(path)
        if src and dst and src["blob_sha"] == dst["blob_sha"] and src["mode"] == dst["mode"]:
            disposition, reason = "already-present", "Exact source/target blob and mode match."
        elif src is None and dst is not None:
            disposition, reason = "reject", "Target-only path is preserved; upstream absence never schedules deletion."
        elif src is not None and dst is not None:
            disposition, reason = "conflict", "Existing target content differs; replacement is outside additive-only planning."
        else:
            disposition, reason = "defer", "New upstream path requires explicit human disposition and provenance review."

        decision = decisions.get(path)
        if decision is not None:
            if not isinstance(decision, dict) or decision.get("disposition") not in DISPOSITIONS:
                raise InputError(f"decisions[{path}] must contain a supported disposition")
            disposition = decision["disposition"]
            reason = _require_text(decision.get("rationale"), f"decisions[{path}].rationale")

        if disposition == "already-present" and not (
            src is not None and dst is not None
            and src["blob_sha"] == dst["blob_sha"] and src["mode"] == dst["mode"]
        ):
            disposition = "conflict"
            reason = "already-present requires exact source/target blob and mode equality."
        if disposition == "import":
            if src is None or dst is not None:
                disposition = "reject"
                reason = "Only absent upstream paths may be proposed for additive import in this initial engine."
            elif src["mode"] not in {"100644", "100755"}:
                disposition = "defer"
                reason = "Symlink and gitlink entries require dedicated link/submodule review before import."
            elif src["provenance"] != "verified" or src["license"] != "compatible" or src["security"] != "clear":
                disposition = "defer"
                reason = "Import is blocked until provenance is verified, license is compatible, and security status is clear."
        if disposition in {"adapt", "conflict", "defer", "reject"}:
            blockers.append({"path": path, "disposition": disposition, "reason": reason})
        changes.append({
            "path": path,
            "change_type": "added" if src is not None and dst is None else (
                "removed-upstream" if src is None and dst is not None else (
                    "unchanged" if src is not None and dst is not None
                    and src["blob_sha"] == dst["blob_sha"] and src["mode"] == dst["mode"]
                    else "modified"
                )
            ),
            "source": src,
            "target": dst,
            "disposition": disposition,
            "rationale": reason,
        })

    if not coverage["complete"]:
        blockers.append({"path": "*", "disposition": "defer", "reason": "Source/target inventory coverage is incomplete."})
    excluded = coverage.get("excluded_paths", [])
    if not isinstance(excluded, list) or any(not isinstance(x, str) or not x for x in excluded):
        raise InputError("coverage.excluded_paths must be an array of non-empty strings")

    if excluded:
        blockers.append({"path": "*", "disposition": "defer", "reason": "Excluded paths prevent a complete import assessment."})

    if not coverage["complete"] or excluded:
        for change in changes:
            if change["disposition"] == "import":
                change["disposition"] = "defer"
                change["rationale"] = "Complete inventory coverage is required before proposing additive imports."
                blockers.append({
                    "path": change["path"],
                    "disposition": "defer",
                    "reason": change["rationale"],
                })

    import_paths = [c["path"] for c in changes if c["disposition"] == "import"]
    plan = {
        "schema_version": PLAN_SCHEMA,
        "source": source,
        "target": target,
        "coverage": {"complete": coverage["complete"], "excluded_paths": sorted(set(excluded))},
        "changes": changes,
        "blockers": blockers,
        "proposed_additive_import_paths": import_paths,
        "plan_status": "blocked" if blockers else ("reviewable" if import_paths else "no_changes"),
        "execution_authorized": False,
        "staging_enabled": False,
        "safety_note": "Planning output only. No provider writes, source execution, staging, merge, or authorization occurs.",
    }
    plan["content_digest"] = hashlib.sha256(_canonical(plan)).hexdigest()
    return plan


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path, help="JSON input containing pinned source/target snapshot projections")
    parser.add_argument("-o", "--output", type=Path, help="write plan JSON to this path; stdout when omitted")
    args = parser.parse_args(argv)
    try:
        data = json.loads(args.input.read_text(encoding="utf-8"))
        plan = build_plan(data)
    except (OSError, json.JSONDecodeError, InputError) as exc:
        print(f"upstream-tree-import: {exc}", file=sys.stderr)
        return 2
    rendered = json.dumps(plan, indent=2, sort_keys=True) + "\n"
    if args.output:
        args.output.write_text(rendered, encoding="utf-8")
    else:
        sys.stdout.write(rendered)
    return 0 if plan["plan_status"] in {"reviewable", "no_changes"} else 1


if __name__ == "__main__":
    raise SystemExit(main())
