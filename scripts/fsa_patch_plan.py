#!/usr/bin/env python3
"""Build a deterministic, read-only patch plan for an existing Git worktree.

This first implementation is intentionally plan-only. It cannot write files,
create commits, update refs, call providers, dispatch workflows, or apply patches.
"""
from __future__ import annotations

import argparse
import difflib
import hashlib
import json
import re
import subprocess
import sys
from dataclasses import asdict, dataclass
from pathlib import Path, PurePosixPath
from typing import Any

MAX_FILE_BYTES = 1_048_576
MAX_CHANGES = 100
REVISION_RE = re.compile(r"^[0-9a-fA-F]{40,64}$")


class PlanError(ValueError):
    """A patch request is unsafe, stale, or malformed."""


@dataclass(frozen=True)
class PlannedFileChange:
    path: str
    old_sha256: str
    new_sha256: str
    old_size: int
    new_size: int
    unified_diff: str


def _canonical_json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _git_head(root: Path) -> str:
    try:
        result = subprocess.run(
            ["git", "-C", str(root), "rev-parse", "--verify", "HEAD"],
            check=True, capture_output=True, text=True, timeout=10,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        raise PlanError(f"cannot verify worktree HEAD: {exc}") from exc
    head = result.stdout.strip()
    if not REVISION_RE.fullmatch(head):
        raise PlanError("git returned an invalid HEAD revision")
    return head.lower()


def _safe_target(root: Path, raw_path: Any) -> tuple[str, Path]:
    if not isinstance(raw_path, str) or not raw_path:
        raise PlanError("each change path must be a non-empty string")
    posix = PurePosixPath(raw_path)
    if posix.is_absolute() or not posix.parts or any(part in ("", ".", "..") for part in posix.parts):
        raise PlanError(f"unsafe repository-relative path: {raw_path!r}")
    normalized = posix.as_posix()
    if normalized != raw_path or "\\" in raw_path:
        raise PlanError(f"path must use normalized POSIX separators: {raw_path!r}")

    parent = root
    for part in posix.parts[:-1]:
        parent = parent / part
        try:
            parent.lstat()
        except FileNotFoundError as exc:
            raise PlanError(f"parent directory does not exist: {raw_path}") from exc
        if parent.is_symlink():
            raise PlanError(f"symlink path components are not permitted: {raw_path}")
        if not parent.is_dir():
            raise PlanError(f"parent component is not a directory: {raw_path}")
        if not parent.resolve(strict=True).is_relative_to(root):
            raise PlanError(f"path escapes repository root: {raw_path}")

    target = parent / posix.parts[-1]
    try:
        target.lstat()
    except FileNotFoundError as exc:
        raise PlanError(f"target does not exist: {raw_path}") from exc
    if target.is_symlink():
        raise PlanError(f"symlink targets are not permitted: {raw_path}")
    if not target.resolve(strict=True).is_relative_to(root):
        raise PlanError(f"path escapes repository root: {raw_path}")
    if not target.is_file():
        raise PlanError(f"target must be an existing regular file: {raw_path}")
    return normalized, target


def build_plan(root_path: str | Path, request: Any) -> dict[str, Any]:
    """Validate and preview a patch request without changing the worktree."""
    root = Path(root_path).resolve(strict=True)
    if not root.is_dir():
        raise PlanError("repository root must be a directory")
    if not isinstance(request, dict):
        raise PlanError("request must be a JSON object")

    base_sha = request.get("base_sha")
    if not isinstance(base_sha, str) or not REVISION_RE.fullmatch(base_sha):
        raise PlanError("base_sha must be a full 40-64 character Git revision")
    observed_head = _git_head(root)
    if observed_head != base_sha.lower():
        raise PlanError(
            f"stale base revision: requested {base_sha.lower()}, observed {observed_head}"
        )

    requested = request.get("changes")
    if not isinstance(requested, list) or not requested:
        raise PlanError("changes must be a non-empty array")
    if len(requested) > MAX_CHANGES:
        raise PlanError(f"changes exceeds the limit of {MAX_CHANGES}")

    paths: set[str] = set()
    planned: list[PlannedFileChange] = []
    for item in requested:
        if not isinstance(item, dict):
            raise PlanError("each change must be an object")
        path, target = _safe_target(root, item.get("path"))
        if path in paths:
            raise PlanError(f"duplicate target path: {path}")
        paths.add(path)

        expected = item.get("expected_sha256")
        if not isinstance(expected, str) or not re.fullmatch(r"[0-9a-fA-F]{64}", expected):
            raise PlanError(f"{path}: expected_sha256 must be a full SHA-256 digest")
        replacement = item.get("replacement")
        if not isinstance(replacement, str):
            raise PlanError(f"{path}: replacement must be UTF-8 text")

        old_bytes = target.read_bytes()
        if len(old_bytes) > MAX_FILE_BYTES:
            raise PlanError(f"{path}: current file exceeds {MAX_FILE_BYTES} bytes")
        if _sha256(old_bytes) != expected.lower():
            raise PlanError(f"{path}: stale content; expected SHA-256 does not match")
        try:
            old_text = old_bytes.decode("utf-8")
            new_bytes = replacement.encode("utf-8")
        except UnicodeError as exc:
            raise PlanError(f"{path}: content must be valid UTF-8") from exc
        if len(new_bytes) > MAX_FILE_BYTES:
            raise PlanError(f"{path}: replacement exceeds {MAX_FILE_BYTES} bytes")
        if old_bytes == new_bytes:
            raise PlanError(f"{path}: replacement is identical; refusing a no-op patch")

        diff = "".join(difflib.unified_diff(
            old_text.splitlines(keepends=True),
            replacement.splitlines(keepends=True),
            fromfile=f"a/{path}", tofile=f"b/{path}",
        ))
        planned.append(PlannedFileChange(
            path=path,
            old_sha256=_sha256(old_bytes),
            new_sha256=_sha256(new_bytes),
            old_size=len(old_bytes),
            new_size=len(new_bytes),
            unified_diff=diff,
        ))

    planned.sort(key=lambda change: change.path)
    payload = {
        "schema_version": 1,
        "mode": "plan_only",
        "repository_root": str(root),
        "base_sha": base_sha.lower(),
        "observed_head_sha": observed_head,
        "changes": [asdict(change) for change in planned],
        "mutations_performed": 0,
        "write_capability": False,
    }
    digest = _sha256(_canonical_json(payload).encode("utf-8"))
    return {**payload, "plan_sha256": digest}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", required=True, type=Path, help="existing Git worktree root")
    parser.add_argument("request", type=Path, help="JSON patch request (read-only)")
    args = parser.parse_args()
    try:
        request = json.loads(args.request.read_text(encoding="utf-8"))
        plan = build_plan(args.root, request)
    except (OSError, json.JSONDecodeError, PlanError) as exc:
        print(f"fsa-patch-plan: {exc}", file=sys.stderr)
        return 2
    print(json.dumps(plan, ensure_ascii=False, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
