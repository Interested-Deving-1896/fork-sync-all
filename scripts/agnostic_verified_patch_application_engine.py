#!/usr/bin/env python3
"""Shared, read-only artifact admission primitives for AVPAE.

This module never applies patches or invokes Git. It opens one regular file
beneath a trusted artifact root without following symlinks, then verifies its
bounded byte length and SHA-256 digest using the opened descriptor.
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


def verify_artifact(root: Path, relative: str, expected_sha256: str,
                    expected_bytes: int | None, max_bytes: int) -> dict[str, Any]:
    """Verify a bounded artifact from one already-opened, no-follow descriptor."""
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
        total = 0
        while True:
            chunk = os.read(fd, min(1024 * 1024, max_bytes - total + 1))
            if not chunk:
                break
            total += len(chunk)
            if total > max_bytes:
                raise PatchAdmissionError("patch artifact exceeds the configured byte limit")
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
        return {
            "path": safe_relative_path(relative),
            "sha256": actual,
            "byte_length": total,
            "verified": True,
        }
    finally:
        os.close(fd)
