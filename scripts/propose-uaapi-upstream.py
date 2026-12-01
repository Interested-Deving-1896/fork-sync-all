#!/usr/bin/env python3
"""Plan or stage a conflict-checked FSA-to-UAAPI upstream contribution.

Only paths declared shared-upstream in config/uaapi-sync-ownership.json are
considered. This tool never pushes, creates PRs, merges, or runs adapters.
"""
from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path


class ProposalError(ValueError):
    pass


def git(repo: Path, *args: str) -> str:
    result = subprocess.run(
        ["git", "-C", str(repo), *args],
        check=False, capture_output=True, text=True,
    )
    if result.returncode:
        raise ProposalError(result.stderr.strip() or f"git {' '.join(args)} failed")
    return result.stdout


def tracked_files(repo: Path, revision: str, directories: list[str], files: list[str]) -> set[str]:
    paths = [*directories, *files]
    output = git(repo, "ls-tree", "-r", "--name-only", revision, "--", *paths)
    return {line for line in output.splitlines() if line}


def consumer_files(root: Path, directories: list[str], files: list[str]) -> set[str]:
    found: set[str] = set()
    for relative in directories:
        folder = root / relative
        if folder.exists():
            if folder.is_symlink():
                raise ProposalError(f"consumer directory is a symlink: {relative}")
            for item in folder.rglob("*"):
                if item.is_symlink():
                    raise ProposalError(f"consumer shared path contains a symlink: {item.relative_to(root)}")
                if item.is_file():
                    found.add(item.relative_to(root).as_posix())
    for relative in files:
        item = root / relative
        if item.is_symlink():
            raise ProposalError(f"consumer shared file is a symlink: {relative}")
        if item.is_file():
            found.add(relative)
    return found


def read_pinned(repo: Path, revision: str, relative: str) -> bytes | None:
    exists = subprocess.run(
        ["git", "-C", str(repo), "cat-file", "-e", f"{revision}:{relative}"],
        check=False, capture_output=True,
    ).returncode == 0
    if not exists:
        return None
    result = subprocess.run(
        ["git", "-C", str(repo), "show", f"{revision}:{relative}"],
        check=True, capture_output=True,
    )
    return result.stdout


def build_plan(consumer_root: Path, upstream_root: Path, pin: str, base_ref: str, manifest: dict) -> dict:
    directories = manifest.get("shared_upstream_directories", [])
    files = manifest.get("shared_upstream_files", [])
    if not isinstance(directories, list) or not isinstance(files, list):
        raise ProposalError("ownership manifest shared paths must be lists")
    pinned_paths = tracked_files(upstream_root, pin, directories, files)
    consumer_paths = consumer_files(consumer_root, directories, files)
    changed = []
    for relative in sorted(pinned_paths | consumer_paths):
        source = consumer_root / relative
        current = source.read_bytes() if source.is_file() else None
        previous = read_pinned(upstream_root, pin, relative)
        if current != previous:
            changed.append(relative)

    pathspecs = [*directories, *files]
    upstream_changed = set(git(
        upstream_root, "diff", "--name-only", f"{pin}..{base_ref}", "--", *pathspecs
    ).splitlines())
    conflicts = sorted(set(changed) & upstream_changed)
    return {
        "pin": pin,
        "base_ref": base_ref,
        "changed": changed,
        "upstream_changed_since_pin": sorted(upstream_changed),
        "conflicts": conflicts,
        "safe_to_propose": not conflicts,
    }


def apply_plan(consumer_root: Path, upstream_root: Path, plan: dict) -> None:
    if plan["conflicts"]:
        raise ProposalError("upstream/consumer conflicts detected; refusing to stage any files")
    for relative in plan["changed"]:
        source = consumer_root / relative
        target = upstream_root / relative
        cursor = upstream_root
        for part in Path(relative).parts:
            cursor = cursor / part
            if cursor.is_symlink():
                raise ProposalError(f"refusing symlink in upstream destination path: {relative}")
        if source.exists():
            if source.is_symlink() or not source.is_file():
                raise ProposalError(f"refusing non-regular consumer file: {relative}")
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, target)
        elif target.exists():
            target.unlink()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--consumer-root", type=Path, required=True)
    parser.add_argument("--upstream-root", type=Path, required=True)
    parser.add_argument("--pin", required=True)
    parser.add_argument("--base-ref", default="origin/main")
    parser.add_argument("--ownership-manifest", type=Path, default=Path("config/uaapi-sync-ownership.json"))
    parser.add_argument("--report-file", type=Path)
    parser.add_argument("--apply", action="store_true", help="stage files in the upstream checkout; does not commit or push")
    args = parser.parse_args()
    try:
        if len(args.pin) != 40 or any(ch not in "0123456789abcdef" for ch in args.pin):
            raise ProposalError("--pin must be a full lowercase 40-character commit SHA")
        consumer = args.consumer_root.resolve(strict=True)
        upstream = args.upstream_root.resolve(strict=True)
        manifest = json.loads(args.ownership_manifest.read_text(encoding="utf-8"))
        plan = build_plan(consumer, upstream, args.pin, args.base_ref, manifest)
        if args.apply and plan["safe_to_propose"]:
            apply_plan(consumer, upstream, plan)
            plan["staged"] = True
        else:
            plan["staged"] = False
        rendered = json.dumps(plan, indent=2) + "\n"
        if args.report_file:
            args.report_file.write_text(rendered, encoding="utf-8")
        print(rendered, end="")
        return 3 if plan["conflicts"] else 0
    except (OSError, json.JSONDecodeError, ProposalError, subprocess.CalledProcessError) as exc:
        print(f"cannot prepare UAAPI upstream proposal: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
