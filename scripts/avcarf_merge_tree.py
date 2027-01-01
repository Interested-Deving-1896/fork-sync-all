#!/usr/bin/env python3
"""Compute a Git merge candidate tree in a disposable isolated object database.

This prototype never updates refs or writes to the input repository. It is not
an environment qualification or provider adapter.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

_SHA = re.compile(r"^(?:[0-9a-f]{40}|[0-9a-f]{64})$")
_BLOCKED_ENV = {
    "GIT_DIR", "GIT_WORK_TREE", "GIT_COMMON_DIR", "GIT_INDEX_FILE",
    "GIT_OBJECT_DIRECTORY", "GIT_ALTERNATE_OBJECT_DIRECTORIES",
    "GIT_CONFIG", "GIT_CONFIG_PARAMETERS", "GIT_CONFIG_COUNT",
    "GIT_REPLACE_REF_BASE", "GIT_NAMESPACE", "GIT_PREFIX",
}


class ReconciliationError(ValueError):
    """Pinned inputs or the local Git environment are unsafe or incomplete."""


def _env() -> dict[str, str]:
    env = {k: v for k, v in os.environ.items() if k not in _BLOCKED_ENV}
    env.update({
        "HOME": os.devnull, "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_CONFIG_GLOBAL": os.devnull, "GIT_NO_REPLACE_OBJECTS": "1",
        "GIT_OPTIONAL_LOCKS": "0", "GIT_TERMINAL_PROMPT": "0",
        "GIT_ATTR_NOSYSTEM": "1", "GIT_ALLOW_PROTOCOL": "",
        "LC_ALL": "C", "TZ": "UTC",
    })
    return env


def _run(repo: Path, args: list[str], timeout: int, *, check: bool = True) -> subprocess.CompletedProcess[str]:
    try:
        result = subprocess.run(
            ["git", "-C", str(repo), "-c", "core.fsmonitor=false", *args], check=False, capture_output=True,
            text=True, encoding="utf-8", errors="replace", env=_env(), timeout=timeout,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise ReconciliationError(f"git invocation failed: {type(exc).__name__}") from exc
    if check and result.returncode != 0:
        raise ReconciliationError(f"git command failed ({result.returncode}): {args[0]}")
    return result


def _snapshot(repo: Path, timeout: int) -> tuple[str, str, str, str]:
    """Capture ref, HEAD, worktree, and local-config identity without exposing config values."""
    refs = _run(repo, ["for-each-ref", "--format=%(refname) %(objectname)"], timeout).stdout
    head = _run(repo, ["rev-parse", "--verify", "HEAD"], timeout).stdout.strip()
    symbolic_head = _run(repo, ["symbolic-ref", "-q", "HEAD"], timeout, check=False)
    head_state = symbolic_head.stdout.strip() if symbolic_head.returncode == 0 else "detached"
    status = _run(repo, ["status", "--porcelain=v1", "--untracked-files=all"], timeout).stdout
    local_config = _run(repo, ["config", "--local", "--null", "--list"], timeout).stdout
    config_digest = hashlib.sha256(local_config.encode("utf-8")).hexdigest()
    return refs, head + "\\n" + head_state, status, config_digest


def _is_ancestor(repo: Path, older: str, newer: str, timeout: int) -> bool:
    result = _run(repo, ["merge-base", "--is-ancestor", older, newer], timeout, check=False)
    if result.returncode not in (0, 1):
        raise ReconciliationError("ancestry check failed")
    return result.returncode == 0


def reconcile_candidate_tree(repo_path: str, base_commit: str, source_commit: str,
                             target_commit: str, timeout_seconds: int = 30) -> dict[str, Any]:
    """Return a candidate tree only when an isolated built-in merge is clean."""
    if type(timeout_seconds) is not int or not 1 <= timeout_seconds <= 120:
        raise ReconciliationError("timeout_seconds must be between 1 and 120")
    repo = Path(repo_path).resolve(strict=True)
    if not repo.is_dir():
        raise ReconciliationError("repository path must be a directory")
    pins = (base_commit, source_commit, target_commit)
    if any(not isinstance(x, str) or not _SHA.fullmatch(x) for x in pins):
        raise ReconciliationError("all commit pins must be full lowercase SHA-1 or SHA-256 IDs")
    if _run(repo, ["rev-parse", "--is-inside-work-tree"], timeout_seconds).stdout.strip() != "true":
        raise ReconciliationError("only non-bare working-tree repositories are supported")
    object_format = _run(repo, ["rev-parse", "--show-object-format"], timeout_seconds).stdout.strip()
    width = {"sha1": 40, "sha256": 64}.get(object_format)
    if width is None or any(len(x) != width for x in pins):
        raise ReconciliationError("object format and pinned object ID widths do not match")

    for label, oid in zip(("base", "source", "target"), pins):
        kind = _run(repo, ["cat-file", "-t", oid], timeout_seconds, check=False)
        if kind.returncode or kind.stdout.strip() != "commit":
            raise ReconciliationError(f"{label}_commit does not identify an available commit object")
    if _run(repo, ["rev-parse", "--is-shallow-repository"], timeout_seconds).stdout.strip() == "true":
        raise ReconciliationError("shallow history is unsupported")
    if _run(repo, ["for-each-ref", "--format=%(refname)", "refs/replace"], timeout_seconds).stdout.strip():
        raise ReconciliationError("replacement refs are unsupported")
    alternate = Path(_run(repo, ["rev-parse", "--git-path", "objects/info/alternates"], timeout_seconds).stdout.strip())
    if not alternate.is_absolute():
        alternate = (repo / alternate).resolve()
    if alternate.exists() and alternate.read_text(encoding="utf-8").strip():
        raise ReconciliationError("alternate object stores are unsupported")
    if not (_is_ancestor(repo, base_commit, source_commit, timeout_seconds)
            and _is_ancestor(repo, base_commit, target_commit, timeout_seconds)):
        raise ReconciliationError("base_commit must be an ancestor of both pinned tips")
    merge_bases = _run(repo, ["merge-base", "--all", source_commit, target_commit], timeout_seconds).stdout.splitlines()
    if len(merge_bases) != 1 or merge_bases[0].strip() != base_commit:
        raise ReconciliationError("the pinned base must be the unique merge base of source and target")

    before = _snapshot(repo, timeout_seconds)
    with tempfile.TemporaryDirectory(prefix="avcarf-objects-") as temp_dir:
        temp = Path(temp_dir)
        isolated = temp / "repo.git"
        _run(temp, ["init", "--quiet", "--bare", f"--object-format={object_format}", str(isolated)], timeout_seconds)
        for key, value in (("core.hooksPath", os.devnull), ("core.attributesFile", os.devnull),
                           ("core.autocrlf", "false"), ("gc.auto", "0")):
            _run(isolated, ["config", key, value], timeout_seconds)

        # Export only objects reachable from the three exact pins; import into
        # the temporary object database without creating or moving any refs.
        try:
            packed = subprocess.run(
                ["git", "-C", str(repo), "pack-objects", "--stdout", "--revs"],
                input=(base_commit + "\n" + source_commit + "\n" + target_commit + "\n").encode("ascii"),
                check=False, capture_output=True, env=_env(), timeout=timeout_seconds,
            )
            if packed.returncode != 0 or not packed.stdout:
                raise ReconciliationError("could not export pinned Git objects")
            indexed = subprocess.run(
                ["git", "-C", str(isolated), "index-pack", "--stdin"],
                input=packed.stdout, check=False, capture_output=True, env=_env(), timeout=timeout_seconds,
            )
            if indexed.returncode != 0:
                raise ReconciliationError("could not import pinned Git objects into isolated database")
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise ReconciliationError(f"isolated object transfer failed: {type(exc).__name__}") from exc

        merged = _run(
            isolated,
            ["-c", "merge.renormalize=false", "merge-tree", "--write-tree", "--messages",
             source_commit, target_commit],
            timeout_seconds, check=False,
        )
        common = {
            "schema_version": 1, "engine": "avcarf-isolated-merge-tree-prototype",
            "object_format": object_format,
            "inputs": {"base_commit": base_commit, "source_commit": source_commit, "target_commit": target_commit},
            "isolated_object_database": True, "source_repository_unchanged": True,
            "refs_updated": False, "read_only_provider_state": True,
            "qualification_status": "not_qualified",
        }
        if merged.returncode == 1:
            outcome = {**common, "verdict": "conflicts_present", "candidate_tree": None,
                       "conflict_diagnostics": merged.stdout.strip()}
        elif merged.returncode != 0:
            raise ReconciliationError("isolated merge-tree computation failed")
        else:
            tree_id = merged.stdout.splitlines()[0].strip() if merged.stdout.splitlines() else ""
            if not _SHA.fullmatch(tree_id) or len(tree_id) != width:
                raise ReconciliationError("Git returned an invalid candidate tree ID")
            if _run(isolated, ["cat-file", "-t", tree_id], timeout_seconds).stdout.strip() != "tree":
                raise ReconciliationError("candidate object is not a tree")
            outcome = {**common, "verdict": "candidate_tree_computed_unqualified", "candidate_tree": tree_id}

    if _snapshot(repo, timeout_seconds) != before:
        raise ReconciliationError("input repository refs or worktree state changed during analysis")
    return outcome


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", required=True)
    parser.add_argument("--base", required=True)
    parser.add_argument("--source", required=True)
    parser.add_argument("--target", required=True)
    parser.add_argument("--timeout", type=int, default=30)
    args = parser.parse_args()
    try:
        result = reconcile_candidate_tree(args.repo, args.base, args.source, args.target, args.timeout)
    except (ReconciliationError, OSError) as exc:
        print(json.dumps({"schema_version": 1, "verdict": "invalid", "candidate_tree": None,
                          "read_only_provider_state": True, "error": str(exc)}, sort_keys=True), file=sys.stderr)
        return 2
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
