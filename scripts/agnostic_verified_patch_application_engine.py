#!/usr/bin/env python3
"""AVPAE artifact admission and local-only isolated patch application.

Patch bytes are admitted through descriptor-relative no-follow opens and
verified by bounded length and SHA-256 before being snapshotted for Git.
Application is local-only and never authorizes provider-side operations.
"""
from __future__ import annotations

import hashlib
import os
from pathlib import Path
import re
import stat
from typing import Any


class PatchAdmissionError(ValueError):
    """Raised when an artifact cannot be safely admitted."""


_HEX_SHA256 = re.compile(r"^[0-9a-f]{64}$")
_DRIVE = re.compile(r"^[A-Za-z]:")


def safe_relative_path(value: Any) -> str:
    """Return a normalized POSIX relative path or reject it."""
    if (not isinstance(value, str) or not value or value.startswith(("/", "\\"))
            or "\\" in value or _DRIVE.match(value) or "\x00" in value):
        raise PatchAdmissionError("artifact path must be a safe POSIX relative path")
    parts = value.split("/")
    if any(part in ("", ".", "..") for part in parts):
        raise PatchAdmissionError("artifact path contains an unsafe component")
    return value


def open_verified_artifact_fd(root: Path, relative: str) -> int:
    """Open a regular artifact via descriptor-relative O_NOFOLLOW traversal.

    The caller owns the returned descriptor and must close it. The root itself
    must be a trusted directory selected by the caller.
    """
    relative = safe_relative_path(relative)
    if (not hasattr(os, "O_NOFOLLOW") or not hasattr(os, "O_DIRECTORY")
            or not hasattr(os, "O_NONBLOCK")
            or os.open not in getattr(os, "supports_dir_fd", set())):
        raise PatchAdmissionError("descriptor-relative no-follow opens are unsupported")
    flags_dir = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
    flags_file = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK
    root_fd = os.open(root, flags_dir)
    current_fd = root_fd
    try:
        for component in relative.split("/")[:-1]:
            next_fd = os.open(component, flags_dir, dir_fd=current_fd)
            if current_fd != root_fd:
                os.close(current_fd)
            current_fd = next_fd
        fd = os.open(relative.split("/")[-1], flags_file, dir_fd=current_fd)
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode):
            os.close(fd)
            raise PatchAdmissionError("patch artifact is not a regular file")
        return fd
    except OSError as exc:
        raise PatchAdmissionError(f"cannot safely open patch artifact: {exc}") from exc
    finally:
        if current_fd != root_fd:
            os.close(current_fd)
        os.close(root_fd)


def read_verified_artifact(root: Path, relative: str, expected_sha256: str,
                           expected_bytes: int | None, max_bytes: int) -> tuple[dict[str, Any], bytes]:
    """Return the exact bounded bytes whose digest was verified on one descriptor."""
    if not isinstance(expected_sha256, str) or not _HEX_SHA256.fullmatch(expected_sha256):
        raise PatchAdmissionError("expected_sha256 must be lowercase SHA-256")
    if expected_bytes is not None and (type(expected_bytes) is not int or expected_bytes < 0):
        raise PatchAdmissionError("expected_bytes must be a non-negative integer")
    if type(max_bytes) is not int or max_bytes < 0 or (expected_bytes is not None and expected_bytes > max_bytes):
        raise PatchAdmissionError("artifact exceeds the configured byte limit")
    fd = open_verified_artifact_fd(root, relative)
    try:
        before = os.fstat(fd)
        if expected_bytes is not None and before.st_size != expected_bytes:
            raise PatchAdmissionError("patch artifact byte-length mismatch")
        if before.st_size > max_bytes:
            raise PatchAdmissionError("patch artifact exceeds the configured byte limit")
        digest = hashlib.sha256()
        chunks: list[bytes] = []
        total = 0
        while True:
            chunk = os.read(fd, min(1024 * 1024, max_bytes - total + 1))
            if not chunk:
                break
            total += len(chunk)
            if total > max_bytes:
                raise PatchAdmissionError("patch artifact exceeds the configured byte limit")
            chunks.append(chunk)
            digest.update(chunk)
        after = os.fstat(fd)
        if (before.st_dev, before.st_ino, before.st_size, before.st_mtime_ns) != (
                after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns):
            raise PatchAdmissionError("patch artifact changed while being verified")
        actual = digest.hexdigest()
        if expected_bytes is not None and total != expected_bytes:
            raise PatchAdmissionError("patch artifact byte-length mismatch")
        if actual != expected_sha256:
            raise PatchAdmissionError("patch artifact digest mismatch")
        metadata = {
            "path": safe_relative_path(relative),
            "sha256": actual,
            "byte_length": total,
            "verified": True,
        }
        return metadata, b"".join(chunks)
    finally:
        os.close(fd)


def verify_artifact(root: Path, relative: str, expected_sha256: str,
                    expected_bytes: int | None, max_bytes: int) -> dict[str, Any]:
    """Verify a bounded artifact from one already-opened, no-follow descriptor."""
    metadata, _ = read_verified_artifact(root, relative, expected_sha256, expected_bytes, max_bytes)
    return metadata


def _write_verified_snapshot(parent: Path, payload: bytes, sequence: int) -> Path:
    """Persist verified bytes in a private engine-owned file for Git to consume."""
    fd, name = tempfile.mkstemp(prefix=f"avpae-patch-{sequence}-", suffix=".patch", dir=parent)
    path = Path(name)
    try:
        os.fchmod(fd, 0o400)
        view = memoryview(payload)
        while view:
            written = os.write(fd, view)
            if written <= 0:
                raise PatchAdmissionError("could not persist verified patch snapshot")
            view = view[written:]
        os.fsync(fd)
    except Exception:
        os.close(fd)
        path.unlink(missing_ok=True)
        raise
    else:
        os.close(fd)
    return path


# Local execution is deliberately separate from artifact admission. The caller
# supplies a local source repository and an artifact root; AVPAE creates a fresh
# clone so application cannot touch the source index, worktree, or refs.
import json
import shutil
import subprocess
import tempfile
import uuid


def _git(repo: Path, *args: str, timeout: int = 30) -> str:
    env = {
        "PATH": os.environ.get("PATH", ""),
        "HOME": os.devnull,
        "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_CONFIG_GLOBAL": os.devnull,
        "GIT_TERMINAL_PROMPT": "0",
        "GIT_OPTIONAL_LOCKS": "0",
        "GIT_PAGER": "cat",
        "GIT_CONFIG_COUNT": "3",
        "GIT_CONFIG_KEY_0": "core.hooksPath",
        "GIT_CONFIG_VALUE_0": os.devnull,
        "GIT_CONFIG_KEY_1": "protocol.file.allow",
        "GIT_CONFIG_VALUE_1": "always",
        "GIT_CONFIG_KEY_2": "core.fsmonitor",
        "GIT_CONFIG_VALUE_2": "false",
    }
    try:
        result = subprocess.run(
            ["git", "-C", str(repo), *args], stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
            encoding="utf-8", errors="replace", timeout=timeout, env=env,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise PatchAdmissionError(f"Git operation unavailable or timed out: {exc}") from exc
    if result.returncode:
        raise PatchAdmissionError(
            f"Git operation failed ({result.returncode}): {result.stderr[-2000:]}"
        )
    return result.stdout.strip()


def _source_fingerprint(source: Path) -> dict[str, str]:
    return {
        "head": _git(source, "rev-parse", "--verify", "HEAD"),
        "tree": _git(source, "rev-parse", "HEAD^{tree}"),
        "status": _git(source, "status", "--porcelain=v1", "--untracked-files=all"),
        "refs": _git(source, "for-each-ref", "--format=%(refname) %(objectname)"),
    }


def apply_patch_sequence(
    source_repository: Path,
    artifact_root: Path,
    patches: list[dict[str, Any]],
    base_commit: str,
    allowed_paths: list[str],
    max_artifact_bytes: int = 8 * 1024 * 1024,
    timeout_seconds: int = 60,
    expected_tree: str | None = None,
) -> dict[str, Any]:
    """Apply digest-pinned patches in order to a fresh temporary clone.

    This is a local execution primitive, not VM qualification. It never commits
    or updates refs. Any failure stops the sequence immediately. A caller must
    not interpret a result as qualified for privileged/hosted execution.
    """
    source = Path(source_repository).resolve(strict=True)
    artifacts = Path(artifact_root).resolve(strict=True)
    if not source.is_dir() or not (source / ".git").exists():
        raise PatchAdmissionError("source_repository must be a Git working repository")
    if not artifacts.is_dir():
        raise PatchAdmissionError("artifact_root must be a directory")
    if not isinstance(base_commit, str) or not re.fullmatch(r"[0-9a-fA-F]{40,64}", base_commit):
        raise PatchAdmissionError("base_commit must be a full Git object ID")
    if type(timeout_seconds) is not int or not 1 <= timeout_seconds <= 600:
        raise PatchAdmissionError("timeout_seconds must be between 1 and 600")
    allow = [safe_relative_path(p) for p in allowed_paths]
    if not isinstance(patches, list) or not patches:
        raise PatchAdmissionError("patches must be a non-empty list")
    if (not isinstance(expected_tree, str)
            or not re.fullmatch(r"(?:[0-9a-f]{40}|[0-9a-f]{64})", expected_tree)):
        raise PatchAdmissionError("expected_tree must be a full lowercase Git tree object ID")

    before = _source_fingerprint(source)
    if before["status"]:
        raise PatchAdmissionError("source repository must be clean before isolated application")
    _git(source, "cat-file", "-e", f"{base_commit}^{{commit}}")
    base_tree = _git(source, "rev-parse", f"{base_commit}^{{tree}}")
    if len(expected_tree) != len(base_tree):
        raise PatchAdmissionError("expected_tree object format does not match the source repository")
    parent = Path(tempfile.mkdtemp(prefix="avpae-"))
    workspace = parent / "workspace"
    marker = parent / ".avpae-owner"
    owner = str(uuid.uuid4())
    marker.write_text(json.dumps({"engine": "AVPAE", "owner": owner}), encoding="utf-8")
    applied: list[dict[str, Any]] = []
    outcome = "blocked"
    error = None
    resulting_tree = None
    changed_paths: list[str] = []
    cleanup = "pending"
    try:
        _git(source, "clone", "--no-hardlinks", "--no-checkout", "--", str(source), str(workspace),
             timeout=timeout_seconds)
        _git(workspace, "checkout", "--detach", base_commit, timeout=timeout_seconds)
        if _git(workspace, "rev-parse", "HEAD") != base_commit:
            raise PatchAdmissionError("isolated workspace did not resolve to the exact requested base")
        if _git(workspace, "rev-parse", "HEAD^{tree}") != base_tree:
            raise PatchAdmissionError("isolated workspace base tree mismatch")

        for index, descriptor in enumerate(patches):
            if not isinstance(descriptor, dict):
                raise PatchAdmissionError("patch descriptors must be objects")
            admitted, verified_bytes = read_verified_artifact(
                artifacts, descriptor.get("path"), descriptor.get("sha256"),
                descriptor.get("byte_length"), max_artifact_bytes,
            )
            # Git consumes only the engine-owned snapshot, never the mutable
            # caller-controlled artifact path that was opened for verification.
            patch_path = _write_verified_snapshot(parent, verified_bytes, index)
            # Reject mode changes that introduce symlinks or gitlinks. More
            # elaborate mode transitions require a separately reviewed contract.
            raw = verified_bytes
            if re.search(rb"^(?:new file mode|old mode|new mode) (?:120000|160000)$", raw, re.M):
                raise PatchAdmissionError("symlink and gitlink patch modes are not supported")
            check = subprocess.run(
                ["git", "-C", str(workspace), "apply", "--index", "--binary", "--check", "--", str(patch_path)],
                stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                timeout=timeout_seconds, env={
                    "PATH": os.environ.get("PATH", ""), "HOME": os.devnull,
                    "GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": os.devnull,
                    "GIT_TERMINAL_PROMPT": "0", "GIT_PAGER": "cat",
                }, check=False,
            )
            if check.returncode:
                outcome = "conflict"
                raise PatchAdmissionError(f"patch {index} failed applicability check: {check.stderr.decode(errors='replace')[-1500:]}")
            applied_run = subprocess.run(
                ["git", "-C", str(workspace), "apply", "--index", "--binary", "--", str(patch_path)],
                stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                timeout=timeout_seconds, env={
                    "PATH": os.environ.get("PATH", ""), "HOME": os.devnull,
                    "GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": os.devnull,
                    "GIT_TERMINAL_PROMPT": "0", "GIT_PAGER": "cat",
                }, check=False,
            )
            if applied_run.returncode:
                outcome = "partial" if applied else "conflict"
                raise PatchAdmissionError(f"patch {index} application failed: {applied_run.stderr.decode(errors='replace')[-1500:]}")
            applied.append({"sequence": index, **admitted})

        names = _git(workspace, "diff", "--cached", "--name-only", "-z").split("\x00")
        changed_paths = sorted(p for p in names if p)
        for path in changed_paths:
            safe_relative_path(path)
            if not any(path == prefix or path.startswith(prefix.rstrip("/") + "/") for prefix in allow):
                raise PatchAdmissionError(f"result contains out-of-scope path: {path}")
        if _git(workspace, "diff-files", "--quiet", "--") != "":
            raise PatchAdmissionError("worktree differs from the applied index")
        untracked = _git(workspace, "ls-files", "--others", "--exclude-standard", "-z")
        if untracked:
            raise PatchAdmissionError("unexpected untracked files appeared in isolated workspace")
        resulting_tree = _git(workspace, "write-tree")
        if resulting_tree != expected_tree:
            raise PatchAdmissionError("resulting tree does not match the required expected_tree postcondition")
        if _source_fingerprint(source) != before:
            raise PatchAdmissionError("source repository changed during isolated application")
        outcome = "applied_verified"
    except (PatchAdmissionError, subprocess.TimeoutExpired, OSError) as exc:
        error = str(exc)
        if outcome not in ("conflict", "partial"):
            outcome = "blocked"
    finally:
        try:
            owner_data = json.loads(marker.read_text(encoding="utf-8"))
            if owner_data != {"engine": "AVPAE", "owner": owner} or marker.parent != parent:
                raise PatchAdmissionError("temporary workspace ownership marker mismatch")
            shutil.rmtree(parent)
            cleanup = "complete"
        except Exception as exc:
            cleanup = "failed"
            if error is None:
                error = f"cleanup failed: {exc}"
            outcome = "partial" if applied else "inconclusive"

    source_unchanged = _source_fingerprint(source) == before
    if not source_unchanged and outcome == "applied_verified":
        outcome = "inconclusive"
        error = "source repository invariance could not be verified after cleanup"
    return {
        "outcome": outcome,
        "base_commit": base_commit,
        "base_tree": base_tree,
        "patches_applied": applied,
        "resulting_tree": resulting_tree,
        "changed_paths": changed_paths,
        "source_repository_unchanged": source_unchanged,
        "cleanup": cleanup,
        "provider_mutations": 0,
        "error": error,
        "qualification": "local-only; disposable VM qualification not established",
    }
