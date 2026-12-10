#!/usr/bin/env python3
"""Provider-neutral, read-only fresh-branch reconstruction planner.

Validates revision-pinned source history and emits a deterministic replay plan
against an exact target base. It never creates refs, applies patches, pushes,
rebases, merges, dispatches workflows, or changes provider state.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path
from typing import Any


class ReconstructionError(ValueError):
    """Raised when reconstruction evidence is malformed or unsafe."""


_SHA = re.compile(r"^(?:[0-9a-f]{40}|[0-9a-f]{64})$")
_SAFE_REF = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._/-]{0,199}$")


def _required_text(obj: dict[str, Any], key: str, context: str) -> str:
    value = obj.get(key)
    if not isinstance(value, str) or not value.strip():
        raise ReconstructionError(f"{context}.{key} must be a non-empty string")
    return value


def _sha(value: Any, context: str) -> str:
    if not isinstance(value, str) or not _SHA.fullmatch(value):
        raise ReconstructionError(f"{context} must be a full 40- or 64-character hexadecimal object ID")
    return value


def _safe_relative_path(value: Any, context: str) -> str:
    if not isinstance(value, str) or not value or value.startswith(("/", "\\\\")):
        raise ReconstructionError(f"{context} must be a safe relative path")
    parts = value.replace("\\\\", "/").split("/")
    if any(part in ("", ".", "..") for part in parts):
        raise ReconstructionError(f"{context} contains an unsafe path component")
    return value


def build_plan(snapshot: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(snapshot, dict) or snapshot.get("schema_version") != 1 or type(snapshot.get("schema_version")) is not int:
        raise ReconstructionError("schema_version must be integer 1")
    reconstruction_id = _required_text(snapshot, "reconstruction_id", "snapshot")
    observed_at = _required_text(snapshot, "observed_at", "snapshot")
    repository = _required_text(snapshot, "repository", "snapshot")
    if repository.count("/") != 1:
        raise ReconstructionError("repository must use owner/name identity")

    target = snapshot.get("target_base")
    source = snapshot.get("source")
    if not isinstance(target, dict) or not isinstance(source, dict):
        raise ReconstructionError("target_base and source objects are required")
    target_repo = _required_text(target, "repository", "target_base")
    target_ref = _required_text(target, "ref", "target_base")
    if not _SAFE_REF.fullmatch(target_ref) or ".." in target_ref or target_ref.endswith(("/", ".")):
        raise ReconstructionError("target_base.ref is not a safe branch/ref name")
    target_sha = _sha(target.get("sha"), "target_base.sha")
    if target.get("exists") is not True:
        raise ReconstructionError("target base existence must be positively verified")
    if type(target.get("protected")) is not bool:
        raise ReconstructionError("target base protection state must be explicitly known")

    source_ref = _required_text(source, "ref", "source")
    source_head = _sha(source.get("head_sha"), "source.head_sha")
    source_base = _sha(source.get("base_sha"), "source.base_sha")
    commits = source.get("commits")
    if not isinstance(commits, list) or not commits:
        raise ReconstructionError("source.commits must be a non-empty oldest-first array")

    incomplete = snapshot.get("incomplete_reasons", [])
    if not isinstance(incomplete, list) or any(not isinstance(x, str) or not x.strip() for x in incomplete):
        raise ReconstructionError("incomplete_reasons must contain non-empty strings")
    blockers = [f"incomplete inventory: {x}" for x in sorted(set(incomplete))]
    seen: set[str] = set()
    expected_parent = source_base
    actions: list[dict[str, Any]] = []
    all_paths: set[str] = set()

    for index, item in enumerate(commits):
        label = f"source.commits[{index}]"
        if not isinstance(item, dict):
            raise ReconstructionError(f"{label} must be an object")
        commit_sha = _sha(item.get("sha"), f"{label}.sha")
        if commit_sha in seen:
            raise ReconstructionError(f"duplicate source commit: {commit_sha}")
        seen.add(commit_sha)
        parents = item.get("parents")
        if not isinstance(parents, list) or len(parents) != 1:
            blockers.append(f"{commit_sha}: merge/root commit requires manual reconstruction")
            parent = None
        else:
            parent = _sha(parents[0], f"{label}.parents[0]")
            if parent != expected_parent:
                blockers.append(f"{commit_sha}: source commit chain is discontinuous")
        patch = item.get("patch")
        if not isinstance(patch, dict):
            raise ReconstructionError(f"{label}.patch must include path and sha256")
        patch_path = _safe_relative_path(patch.get("path"), f"{label}.patch.path")
        digest = patch.get("sha256")
        if not isinstance(digest, str) or not re.fullmatch(r"[0-9a-f]{64}", digest):
            raise ReconstructionError(f"{label}.patch.sha256 must be a lowercase SHA-256 digest")
        changed_paths = item.get("changed_paths")
        if not isinstance(changed_paths, list) or not changed_paths:
            blockers.append(f"{commit_sha}: changed-path inventory is missing")
            changed_paths = []
        normalized_paths = []
        for path in changed_paths:
            safe_path = _safe_relative_path(path, f"{label}.changed_paths[]")
            normalized_paths.append(safe_path)
            all_paths.add(safe_path)
        actions.append({
            "sequence": index + 1,
            "operation": "replay_reviewed_patch",
            "source_commit": commit_sha,
            "source_parent": parent,
            "patch_artifact": patch_path,
            "patch_sha256": digest,
            "changed_paths": sorted(set(normalized_paths)),
            "execution": "not_authorized_plan_only",
        })
        expected_parent = commit_sha

    if expected_parent != source_head:
        blockers.append("source commit inventory does not terminate at source.head_sha")
    if source_base == source_head:
        blockers.append("source range is empty; no changes are available to reconstruct")
    if target_repo != repository:
        blockers.append("cross-repository target requires an explicit provider adapter and authorization")
    if source.get("complete") is not True:
        blockers.append("source commit and changed-path inventory is not positively complete")

    blockers = sorted(set(blockers))
    return {
        "schema_version": 1,
        "engine": "agnostic-fresh-branch-reconstruction",
        "reconstruction_id": reconstruction_id,
        "observed_at": observed_at,
        "repository": repository,
        "source": {"ref": source_ref, "base_sha": source_base, "head_sha": source_head},
        "target_base": {"repository": target_repo, "ref": target_ref, "sha": target_sha},
        "status": "blocked" if blockers else "planned",
        "read_only": True,
        "create_branch": False,
        "apply_patches": False,
        "push": False,
        "rebase": False,
        "force_push": False,
        "merge": False,
        "mirror_propagation": False,
        "changed_paths": sorted(all_paths),
        "actions": actions if not blockers else [],
        "blockers": blockers,
        "execution": "none",
    }


def verify_patch_artifacts(snapshot: dict[str, Any], root: Path) -> list[str]:
    """Verify patch bytes without applying them; return verified relative paths."""
    report = build_plan(snapshot)
    if report["status"] != "planned":
        raise ReconstructionError("cannot verify artifacts for a blocked reconstruction plan")
    verified: list[str] = []
    for action in report["actions"]:
        relative = _safe_relative_path(action["patch_artifact"], "patch_artifact")
        candidate = root / relative
        cursor = root
        for component in relative.split("/"):
            cursor = cursor / component
            if cursor.is_symlink():
                raise ReconstructionError(f"patch artifact path contains a symlink: {relative}")
        path = candidate.resolve()
        root_resolved = root.resolve()
        if root_resolved not in path.parents:
            raise ReconstructionError("patch artifact escapes the supplied artifact root")
        if not path.is_file():
            raise ReconstructionError(f"patch artifact is missing or is a symlink: {relative}")
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        if digest != action["patch_sha256"]:
            raise ReconstructionError(f"patch artifact digest mismatch: {relative}")
        verified.append(relative)
    return verified


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", required=True, help="revision-pinned reconstruction snapshot JSON")
    parser.add_argument("--format", choices=("json", "markdown"), default="json")
    parser.add_argument("--verify-patches", metavar="DIRECTORY", help="verify patch artifact bytes without applying them")
    args = parser.parse_args()
    try:
        snapshot = json.loads(Path(args.input).read_text(encoding="utf-8"))
        report = build_plan(snapshot)
        if args.verify_patches:
            report["verified_patch_artifacts"] = verify_patch_artifacts(snapshot, Path(args.verify_patches))
    except (OSError, json.JSONDecodeError, ReconstructionError) as exc:
        print(f"fresh-branch-reconstruction: {exc}", file=sys.stderr)
        return 2
    if args.format == "json":
        output = json.dumps(report, indent=2, sort_keys=True) + "\\n"
    else:
        lines = [
            f"# Fresh-branch reconstruction — {report['repository']}", "",
            f"- Status: **{report['status']}**",
            f"- Source: {report['source']['ref']} @ {report['source']['head_sha']}",
            f"- Target: {report['target_base']['ref']} @ {report['target_base']['sha']}",
            "- Mode: read-only plan; patches are not applied and no branch is created", "",
            "| # | Source commit | Patch artifact | Changed paths |",
            "|---:|---|---|---:|",
        ]
        lines.extend(f"| {a['sequence']} | {a['source_commit'][:12]} | {a['patch_artifact']} | {len(a['changed_paths'])} |" for a in report["actions"])
        lines += ["", "## Blockers", ""] + ([f"- {x}" for x in report["blockers"]] or ["- None."])
        lines += ["", "No branch creation, patch application, push, rebase, force-push, merge, or mirror propagation is performed.", ""]
        output = "\\n".join(lines)
    sys.stdout.write(output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
