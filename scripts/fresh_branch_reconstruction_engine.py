#!/usr/bin/env python3
"""Read-only, Git-evidence-verified fresh-branch reconstruction planner."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import sys
from typing import Any


class ReconstructionError(ValueError):
    """Raised when reconstruction evidence is malformed or unsafe."""


_SHA = re.compile(r"^(?:[0-9a-f]{40}|[0-9a-f]{64})$")
_DRIVE = re.compile(r"^[A-Za-z]:")
_FORBIDDEN_REF = re.compile(r"[\x00-\x20\x7f~^:?*\[\\]")
_HEX = re.compile(r"^[0-9a-f]{64}$")


def _required_text(obj: dict[str, Any], key: str, context: str) -> str:
    value = obj.get(key)
    if not isinstance(value, str) or not value.strip():
        raise ReconstructionError(f"{context}.{key} must be a non-empty string")
    return value


def _sha(value: Any, context: str) -> str:
    if not isinstance(value, str) or not _SHA.fullmatch(value):
        raise ReconstructionError(f"{context} must be a full 40- or 64-character lowercase object ID")
    return value


def _safe_relative_path(value: Any, context: str) -> str:
    if (not isinstance(value, str) or not value or value.startswith(("/", "\\"))
            or "\\" in value or _DRIVE.match(value) or "\x00" in value):
        raise ReconstructionError(f"{context} must be a safe POSIX relative path")
    parts = value.split("/")
    if any(part in ("", ".", "..") for part in parts):
        raise ReconstructionError(f"{context} contains an unsafe path component")
    return value


def _git_ref(value: Any, context: str) -> str:
    if not isinstance(value, str) or not value or value.startswith("-"):
        raise ReconstructionError(f"{context} is not a valid Git branch ref")
    if (_FORBIDDEN_REF.search(value) or value.startswith("/") or value.endswith(("/", "."))
            or "//" in value or ".." in value or "@{" in value):
        raise ReconstructionError(f"{context} is not a valid Git branch ref")
    if any(part.startswith(".") or part.endswith(".lock") for part in value.split("/")):
        raise ReconstructionError(f"{context} is not a valid Git branch ref")
    try:
        checked = subprocess.run(
            ["git", "check-ref-format", "--branch", value],
            check=False, capture_output=True, text=True, timeout=10,
            env={"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "GIT_TERMINAL_PROMPT": "0"},
        )
    except (OSError, subprocess.SubprocessError) as exc:
        raise ReconstructionError(f"cannot validate {context} with Git: {exc}") from exc
    if checked.returncode != 0:
        raise ReconstructionError(f"{context} is not accepted by git check-ref-format")
    return value


def _repository(value: Any, context: str) -> str:
    if not isinstance(value, str) or value.count("/") != 1:
        raise ReconstructionError(f"{context} must use owner/name identity")
    owner, name = value.split("/")
    component = re.compile(r"^[A-Za-z0-9](?:[A-Za-z0-9._-]{0,98}[A-Za-z0-9])?$")
    if not component.fullmatch(owner) or not component.fullmatch(name) or owner in (".", "..") or name in (".", ".."):
        raise ReconstructionError(f"{context} contains an invalid owner or repository component")
    return value


def _git(repo: Path, *args: str) -> str:
    try:
        result = subprocess.run(
            ["git", "--no-replace-objects", "-C", str(repo), *args], check=True, capture_output=True,
            text=True, encoding="utf-8", errors="strict", timeout=30,
            env={"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "GIT_TERMINAL_PROMPT": "0"},
        )
    except (OSError, subprocess.SubprocessError) as exc:
        raise ReconstructionError(f"Git evidence inspection failed: {exc}") from exc
    return result.stdout.strip()


def _normalize_remote(url: str) -> str:
    value = url.strip()
    value = re.sub(r"^(?:https?://|ssh://git@)", "", value)
    value = re.sub(r"^git@([^:]+):", r"\1/", value)
    value = value.removesuffix(".git").rstrip("/")
    if "@" in value.split("/", 1)[0]:
        value = value.split("@", 1)[1]
    return value.lower()


def verify_git_evidence(snapshot: dict[str, Any], repository_path: Path) -> dict[str, Any]:
    """Inspect Git objects/ancestry locally; never checks out or executes source content."""
    repo = repository_path.resolve(strict=True)
    if not repo.is_dir():
        raise ReconstructionError("Git evidence path must be a repository directory")
    expected_repo = _repository(_required_text(snapshot, "repository", "snapshot"), "repository")
    top = Path(_git(repo, "rev-parse", "--show-toplevel")).resolve()
    if top != repo:
        repo = top
    remotes = _git(repo, "remote", "-v").splitlines()
    origin = next((line.split()[1] for line in remotes if line.split()[0] == "origin"), None)
    if not origin or _normalize_remote(origin) != f"github.com/{expected_repo}".lower():
        raise ReconstructionError("origin remote does not authenticate the declared GitHub repository identity")

    target = snapshot.get("target_base")
    source = snapshot.get("source")
    if not isinstance(target, dict) or not isinstance(source, dict):
        raise ReconstructionError("target_base and source objects are required")
    target_sha = _sha(target.get("sha"), "target_base.sha")
    target_ref = _git_ref(_required_text(target, "ref", "target_base"), "target_base.ref")
    source_ref = _git_ref(_required_text(source, "ref", "source"), "source.ref")
    base_sha = _sha(source.get("base_sha"), "source.base_sha")
    head_sha = _sha(source.get("head_sha"), "source.head_sha")
    commits = source.get("commits")
    if not isinstance(commits, list) or not commits:
        raise ReconstructionError("source.commits must be a non-empty array")

    for oid, label in ((target_sha, "target base"), (base_sha, "source base"), (head_sha, "source head")):
        kind = _git(repo, "cat-file", "-t", oid)
        if kind != "commit":
            raise ReconstructionError(f"{label} object is not a Git commit")
    target_ref_sha = _git(repo, "rev-parse", "--verify", f"refs/heads/{target_ref}^{{commit}}")
    source_ref_sha = _git(repo, "rev-parse", "--verify", f"refs/heads/{source_ref}^{{commit}}")
    if target_ref_sha != target_sha:
        raise ReconstructionError("target ref does not resolve to the pinned target base SHA")
    if source_ref_sha != head_sha:
        raise ReconstructionError("source ref does not resolve to the pinned source head SHA")
    if _git(repo, "merge-base", "--is-ancestor", base_sha, head_sha) == "":
        pass
    # --is-ancestor returns zero on success; subprocess errors are raised otherwise.
    if len(commits) != len(set(_sha(item.get("sha"), "source commit sha") for item in commits if isinstance(item, dict))):
        raise ReconstructionError("source commit inventory contains duplicates")

    expected_parent = base_sha
    verified_commits = []
    for index, item in enumerate(commits):
        if not isinstance(item, dict):
            raise ReconstructionError(f"source.commits[{index}] must be an object")
        oid = _sha(item.get("sha"), f"source.commits[{index}].sha")
        raw = _git(repo, "show", "-s", "--format=%P", oid)
        actual_parents = raw.split() if raw else []
        supplied_parents = item.get("parents")
        if not isinstance(supplied_parents, list) or supplied_parents != actual_parents:
            raise ReconstructionError(f"Git parent evidence mismatch for {oid}")
        if len(actual_parents) != 1 or actual_parents[0] != expected_parent:
            raise ReconstructionError(f"Git history is not the declared oldest-first linear chain at {oid}")
        verified_commits.append(oid)
        expected_parent = oid
    if expected_parent != head_sha:
        raise ReconstructionError("verified Git commit inventory does not terminate at source head")
    return {
        "verifier": "afbre-git-object-inspector-v1",
        "repository": expected_repo,
        "git_top_level": str(repo),
        "target_base_sha": target_sha,
        "source_base_sha": base_sha,
        "source_head_sha": head_sha,
        "verified_commits": verified_commits,
        "object_format": _git(repo, "rev-parse", "--show-object-format"),
        "read_only": True,
    }


def build_plan(snapshot: dict[str, Any], git_evidence: dict[str, Any] | None = None) -> dict[str, Any]:
    if not isinstance(snapshot, dict) or type(snapshot.get("schema_version")) is not int or snapshot.get("schema_version") != 1:
        raise ReconstructionError("schema_version must be integer 1")
    reconstruction_id = _required_text(snapshot, "reconstruction_id", "snapshot")
    observed_at = _required_text(snapshot, "observed_at", "snapshot")
    repository = _repository(_required_text(snapshot, "repository", "snapshot"), "repository")
    target, source = snapshot.get("target_base"), snapshot.get("source")
    if not isinstance(target, dict) or not isinstance(source, dict):
        raise ReconstructionError("target_base and source objects are required")
    target_repo = _repository(_required_text(target, "repository", "target_base"), "target_base.repository")
    target_ref = _git_ref(_required_text(target, "ref", "target_base"), "target_base.ref")
    target_sha = _sha(target.get("sha"), "target_base.sha")
    if target.get("exists") is not True:
        raise ReconstructionError("target base existence must be positively verified")
    if type(target.get("protected")) is not bool:
        raise ReconstructionError("target base protection state must be explicitly known")
    source_ref = _git_ref(_required_text(source, "ref", "source"), "source.ref")
    source_head = _sha(source.get("head_sha"), "source.head_sha")
    source_base = _sha(source.get("base_sha"), "source.base_sha")
    commits = source.get("commits")
    if not isinstance(commits, list) or not commits:
        raise ReconstructionError("source.commits must be a non-empty oldest-first array")

    blockers = []
    incomplete = snapshot.get("incomplete_reasons", [])
    if not isinstance(incomplete, list) or any(not isinstance(x, str) or not x.strip() for x in incomplete):
        raise ReconstructionError("incomplete_reasons must contain non-empty strings")
    blockers.extend(f"incomplete inventory: {x}" for x in sorted(set(incomplete)))
    if git_evidence is None:
        blockers.append("independent local Git object/parent/remote inspection is required")
    else:
        expected = [item.get("sha") for item in commits if isinstance(item, dict)]
        if (git_evidence.get("verifier") != "afbre-git-object-inspector-v1"
                or git_evidence.get("repository") != repository
                or git_evidence.get("target_base_sha") != target_sha
                or git_evidence.get("source_base_sha") != source_base
                or git_evidence.get("source_head_sha") != source_head
                or git_evidence.get("verified_commits") != expected
                or git_evidence.get("read_only") is not True):
            blockers.append("independent Git inspection evidence does not match this snapshot")

    seen, expected_parent, actions, all_paths = set(), source_base, [], set()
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
        if not isinstance(digest, str) or not _HEX.fullmatch(digest):
            raise ReconstructionError(f"{label}.patch.sha256 must be a lowercase SHA-256 digest")
        changed_paths = item.get("changed_paths")
        if not isinstance(changed_paths, list) or not changed_paths:
            blockers.append(f"{commit_sha}: changed-path inventory is missing")
            changed_paths = []
        normalized = [_safe_relative_path(p, f"{label}.changed_paths[]") for p in changed_paths]
        all_paths.update(normalized)
        actions.append({
            "sequence": index + 1, "operation": "replay_reviewed_patch",
            "source_commit": commit_sha, "source_parent": parent,
            "patch_artifact": patch_path, "patch_sha256": digest,
            "changed_paths": sorted(set(normalized)), "execution": "not_authorized_plan_only",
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
        "schema_version": 1, "engine": "agnostic-fresh-branch-reconstruction",
        "reconstruction_id": reconstruction_id, "observed_at": observed_at,
        "repository": repository,
        "source": {"ref": source_ref, "base_sha": source_base, "head_sha": source_head},
        "target_base": {"repository": target_repo, "ref": target_ref, "sha": target_sha},
        "status": "blocked" if blockers else "planned", "read_only": True,
        "create_branch": False, "apply_patches": False, "push": False,
        "rebase": False, "force_push": False, "merge": False,
        "mirror_propagation": False, "changed_paths": sorted(all_paths),
        "actions": actions if not blockers else [], "blockers": blockers,
        "execution": "none", "git_evidence": git_evidence,
    }


def _open_verified_artifact(root: Path, relative: str) -> int:
    relative = _safe_relative_path(relative, "patch_artifact")
    if (not hasattr(os, "O_NOFOLLOW") or not hasattr(os, "O_DIRECTORY")
            or os.open not in getattr(os, "supports_dir_fd", set())):
        raise ReconstructionError("descriptor-relative no-follow artifact verification is unsupported on this platform")
    flags_dir = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
    flags_file = os.O_RDONLY | os.O_NOFOLLOW
    root_fd = os.open(root, flags_dir)
    current_fd = root_fd
    try:
        for component in relative.split("/")[:-1]:
            next_fd = os.open(component, flags_dir, dir_fd=current_fd)
            if current_fd != root_fd:
                os.close(current_fd)
            current_fd = next_fd
        fd = os.open(relative.split("/")[-1], flags_file, dir_fd=current_fd)
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            os.close(fd)
            raise ReconstructionError(f"patch artifact is not a regular file: {relative}")
        return fd
    except OSError as exc:
        raise ReconstructionError(f"cannot safely open patch artifact {relative}: {exc}") from exc
    finally:
        if current_fd != root_fd:
            os.close(current_fd)
        os.close(root_fd)


def verify_patch_artifacts(snapshot: dict[str, Any], root: Path, git_evidence: dict[str, Any]) -> list[str]:
    report = build_plan(snapshot, git_evidence)
    if report["status"] != "planned":
        raise ReconstructionError("cannot verify artifacts for a blocked reconstruction plan")
    verified = []
    for action in report["actions"]:
        fd = _open_verified_artifact(root, action["patch_artifact"])
        try:
            digest = hashlib.sha256()
            while True:
                chunk = os.read(fd, 1024 * 1024)
                if not chunk:
                    break
                digest.update(chunk)
            if digest.hexdigest() != action["patch_sha256"]:
                raise ReconstructionError(f"patch artifact digest mismatch: {action['patch_artifact']}")
        finally:
            os.close(fd)
        verified.append(action["patch_artifact"])
    return verified


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", required=True)
    parser.add_argument("--git-repository", required=True, help="local clone used only for read-only Git object inspection")
    parser.add_argument("--format", choices=("json", "markdown"), default="json")
    parser.add_argument("--verify-patches", metavar="DIRECTORY")
    args = parser.parse_args()
    try:
        snapshot = json.loads(Path(args.input).read_text(encoding="utf-8"))
        evidence = verify_git_evidence(snapshot, Path(args.git_repository))
        report = build_plan(snapshot, evidence)
        if args.verify_patches:
            report["verified_patch_artifacts"] = verify_patch_artifacts(snapshot, Path(args.verify_patches), evidence)
    except (OSError, json.JSONDecodeError, ReconstructionError) as exc:
        print(f"fresh-branch-reconstruction: {exc}", file=sys.stderr)
        return 2
    if args.format == "json":
        output = json.dumps(report, indent=2, sort_keys=True) + "\n"
    else:
        lines = [
            f"# Fresh-branch reconstruction — {report['repository']}", "",
            f"- Status: **{report['status']}**",
            f"- Source: {report['source']['ref']} @ {report['source']['head_sha']}",
            f"- Target: {report['target_base']['ref']} @ {report['target_base']['sha']}",
            "- Evidence: independently inspected local Git objects and parent chain",
            "- Mode: read-only plan; patches are not applied and no branch is created", "",
            "| # | Source commit | Patch artifact | Changed paths |",
            "|---:|---|---|---:|",
        ]
        lines.extend(f"| {a['sequence']} | {a['source_commit'][:12]} | {a['patch_artifact']} | {len(a['changed_paths'])} |" for a in report["actions"])
        lines += ["", "## Blockers", ""] + ([f"- {x}" for x in report["blockers"]] or ["- None."])
        lines += ["", "No branch creation, patch application, push, rebase, force-push, merge, or mirror propagation is performed.", ""]
        output = "\n".join(lines)
    sys.stdout.write(output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
