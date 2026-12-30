#!/usr/bin/env python3
"""Read-only, exact-object Git ancestry inspection for AVCARF.

This module does not merge, write objects, create worktrees, update refs, or
claim that a conflict inventory is complete. It is an analysis primitive only.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

_SHA = re.compile(r"^(?:[0-9a-f]{40}|[0-9a-f]{64})$")
_BLOCKED_ENV = {
    "GIT_DIR", "GIT_WORK_TREE", "GIT_COMMON_DIR", "GIT_INDEX_FILE",
    "GIT_OBJECT_DIRECTORY", "GIT_ALTERNATE_OBJECT_DIRECTORIES",
    "GIT_CONFIG", "GIT_CONFIG_PARAMETERS", "GIT_CONFIG_COUNT",
    "GIT_REPLACE_REF_BASE", "GIT_NAMESPACE",
}


class InspectionError(ValueError):
    """Repository or pinned-object evidence is unsafe or incomplete."""


def _run(repo: Path, args: list[str], timeout: int) -> str:
    env = {k: v for k, v in os.environ.items() if k not in _BLOCKED_ENV}
    env.update({
        "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_CONFIG_GLOBAL": os.devnull,
        "GIT_NO_REPLACE_OBJECTS": "1",
        "GIT_OPTIONAL_LOCKS": "0",
        "GIT_TERMINAL_PROMPT": "0",
        "GIT_ATTR_NOSYSTEM": "1",
        "GIT_ALLOW_PROTOCOL": "",
    })
    try:
        result = subprocess.run(
            ["git", "-C", str(repo), *args],
            check=False, capture_output=True, text=True, encoding="utf-8",
            errors="replace", env=env, timeout=timeout,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise InspectionError(f"git invocation failed: {type(exc).__name__}") from exc
    if result.returncode != 0:
        # Do not echo arbitrary stderr: repository-controlled diagnostics may
        # contain paths, configuration, or other sensitive material.
        raise InspectionError(f"git command failed ({result.returncode}): {args[0]}")
    return result.stdout.strip()


def _object_id(value: Any, field: str) -> str:
    if not isinstance(value, str) or not _SHA.fullmatch(value):
        raise InspectionError(f"{field} must be a full lowercase SHA-1 or SHA-256 object ID")
    return value


def inspect_repository(repo_path: str, base_commit: str, source_commit: str,
                       target_commit: str, timeout_seconds: int = 10) -> dict[str, Any]:
    """Inspect exact commit objects without mutating repository state."""
    if type(timeout_seconds) is not int or not 1 <= timeout_seconds <= 120:
        raise InspectionError("timeout_seconds must be between 1 and 120")
    repo = Path(repo_path).resolve(strict=True)
    if not repo.is_dir():
        raise InspectionError("repository path must be a directory")

    base = _object_id(base_commit, "base_commit")
    source = _object_id(source_commit, "source_commit")
    target = _object_id(target_commit, "target_commit")

    if _run(repo, ["rev-parse", "--is-inside-work-tree"], timeout_seconds) != "true":
        raise InspectionError("only non-bare working-tree repositories are supported")
    object_format = _run(repo, ["rev-parse", "--show-object-format"], timeout_seconds)
    expected_length = 40 if object_format == "sha1" else 64 if object_format == "sha256" else 0
    if not expected_length or any(len(x) != expected_length for x in (base, source, target)):
        raise InspectionError("object format and pinned object ID widths do not match")

    # Validate the exact endpoint objects even when history is shallow.
    # Shallow history limits ancestry evidence; it must not turn nonexistent
    # or non-commit pins into apparently accepted inputs.
    for name, oid in (("base_commit", base), ("source_commit", source), ("target_commit", target)):
        if _run(repo, ["cat-file", "-t", oid], timeout_seconds) != "commit":
            raise InspectionError(f"{name} does not identify a commit object")

    if _run(repo, ["rev-parse", "--is-shallow-repository"], timeout_seconds) == "true":
        return _report(object_format, base, source, target, "shallow_or_incomplete",
                       [], "history is shallow; ancestry cannot be established")

    # Reject repository features that can make object identity depend on
    # external stores or replacement mappings.
    replacement_refs = _run(repo, ["for-each-ref", "--format=%(refname)", "refs/replace"], timeout_seconds)
    if replacement_refs:
        raise InspectionError("replacement refs are present")
    alternates = Path(_run(repo, ["rev-parse", "--git-path", "objects/info/alternates"], timeout_seconds))
    if not alternates.is_absolute():
        alternates = (repo / alternates).resolve()
    if alternates.exists() and alternates.read_text(encoding="utf-8").strip():
        raise InspectionError("alternate object store is configured")

    source_in_target = _is_ancestor(repo, source, target, timeout_seconds)
    target_in_source = _is_ancestor(repo, target, source, timeout_seconds)
    merge_bases_text = _merge_bases(repo, source, target, timeout_seconds) if not (source_in_target or target_in_source) else ""
    merge_bases = sorted(set(merge_bases_text.splitlines())) if merge_bases_text else []

    # The supplied base is evidence, not a free-form third commit. For a
    # related history it must be an ancestor of both endpoints and one of the
    # actual best merge bases. For unrelated histories, it must at least belong
    # to one endpoint's ancestry; an unrelated arbitrary object is rejected.
    base_in_source = _is_ancestor(repo, base, source, timeout_seconds)
    base_in_target = _is_ancestor(repo, base, target, timeout_seconds)
    if merge_bases:
        if not (base_in_source and base_in_target and base in merge_bases):
            raise InspectionError("base_commit must be a merge base ancestor of both source and target")
    elif not (base_in_source or base_in_target):
        raise InspectionError("base_commit must belong to the source or target ancestry")

    if source_in_target:
        classification = "up_to_date"
        decision = "no_op"
        explanation = "source commit is already contained in target history"
    elif target_in_source:
        classification = "fast_forward_candidate"
        decision = "analysis_only"
        explanation = "target is an ancestor of source; no ref update was attempted"
    elif not merge_bases:
        classification = "unrelated"
        decision = "manual_review_required"
        explanation = "no merge base exists between source and target"
    else:
        classification = "divergent"
        decision = "manual_review_required" if len(merge_bases) != 1 else "analysis_only"
        explanation = ("multiple merge bases require manual review" if len(merge_bases) != 1
                       else "one merge base exists; content conflicts were not computed")

    return {
        "schema_version": 1,
        "engine": "avcarf-read-only-git-inspector",
        "object_format": object_format,
        "inputs": {"base_commit": base, "source_commit": source, "target_commit": target},
        "classification": classification,
        "merge_bases": merge_bases,
        "merge_base_count": len(merge_bases),
        "source_is_ancestor_of_target": source_in_target,
        "target_is_ancestor_of_source": target_in_source,
        "inventory_complete": False,
        "candidate_tree": None,
        "decision": decision,
        "read_only": True,
        "repository_mutation_attempted": False,
        "explanation": explanation,
    }


def _is_ancestor(repo: Path, older: str, newer: str, timeout: int) -> bool:
    env = {k: v for k, v in os.environ.items() if k not in _BLOCKED_ENV}
    env.update({
        "GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": os.devnull,
        "GIT_NO_REPLACE_OBJECTS": "1", "GIT_OPTIONAL_LOCKS": "0",
        "GIT_TERMINAL_PROMPT": "0", "GIT_ATTR_NOSYSTEM": "1",
        "GIT_ALLOW_PROTOCOL": "",
    })
    try:
        result = subprocess.run(
            ["git", "-C", str(repo), "merge-base", "--is-ancestor", older, newer],
            check=False, capture_output=True, env=env, timeout=timeout,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise InspectionError(f"ancestry check failed: {type(exc).__name__}") from exc
    if result.returncode not in (0, 1):
        raise InspectionError("ancestry check failed")
    return result.returncode == 0



def _merge_bases(repo: Path, left: str, right: str, timeout: int) -> str:
    env = {k: v for k, v in os.environ.items() if k not in _BLOCKED_ENV}
    env.update({
        "GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": os.devnull,
        "GIT_NO_REPLACE_OBJECTS": "1", "GIT_OPTIONAL_LOCKS": "0",
        "GIT_TERMINAL_PROMPT": "0", "GIT_ATTR_NOSYSTEM": "1",
        "GIT_ALLOW_PROTOCOL": "",
    })
    try:
        result = subprocess.run(
            ["git", "-C", str(repo), "merge-base", "--all", left, right],
            check=False, capture_output=True, text=True, encoding="utf-8",
            errors="replace", env=env, timeout=timeout,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise InspectionError(f"merge-base analysis failed: {type(exc).__name__}") from exc
    if result.returncode not in (0, 1):
        raise InspectionError("merge-base analysis failed")
    return result.stdout.strip() if result.returncode == 0 else ""


def _report(object_format: str, base: str, source: str, target: str,
            classification: str, merge_bases: list[str], explanation: str) -> dict[str, Any]:
    return {
        "schema_version": 1, "engine": "avcarf-read-only-git-inspector",
        "object_format": object_format,
        "inputs": {"base_commit": base, "source_commit": source, "target_commit": target},
        "classification": classification, "merge_bases": merge_bases,
        "merge_base_count": len(merge_bases), "inventory_complete": False,
        "candidate_tree": None, "decision": "manual_review_required",
        "read_only": True, "repository_mutation_attempted": False,
        "explanation": explanation,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", required=True, help="existing local Git working-tree path")
    parser.add_argument("--base", required=True, help="full base commit object ID")
    parser.add_argument("--source", required=True, help="full source commit object ID")
    parser.add_argument("--target", required=True, help="full target commit object ID")
    parser.add_argument("--timeout", type=int, default=10, help="per-command timeout (1..120 seconds)")
    args = parser.parse_args()
    try:
        report = inspect_repository(args.repo, args.base, args.source, args.target, args.timeout)
    except (InspectionError, OSError) as exc:
        print(json.dumps({"schema_version": 1, "classification": "invalid",
                          "decision": "fail_closed", "read_only": True,
                          "error": str(exc)}, sort_keys=True), file=sys.stderr)
        return 2
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
