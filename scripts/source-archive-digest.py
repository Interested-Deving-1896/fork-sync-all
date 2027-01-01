#!/usr/bin/env python3
"""Compute a deterministic SHA-256 digest for an untrusted source tar archive.

The normalizer hashes regular-file paths and bytes only. It ignores archive
metadata, directory entries, and any .git directory. It rejects links, special
files, unsafe paths, duplicate paths, and resource-limit violations. It never
extracts files or executes source content.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
import tarfile
from pathlib import PurePosixPath

DOMAIN = b"FSA-SOURCE-SNAPSHOT-V1\0"
DEFAULT_MAX_FILES = 200_000
DEFAULT_MAX_BYTES = 2 * 1024 * 1024 * 1024


class ArchiveError(ValueError):
    pass


def normalized_name(raw: str) -> str:
    if not isinstance(raw, str) or not raw or "\0" in raw or "\\" in raw:
        raise ArchiveError("archive contains an invalid path")
    # Reject rather than silently canonicalize repeated separators or dot
    # components; otherwise two distinct archive names could alias.
    raw_parts = raw.split("/")
    if any(part in ("", ".", "..") for part in raw_parts):
        raise ArchiveError(f"unsafe archive path: {raw!r}")
    path = PurePosixPath(raw)
    if path.is_absolute():
        raise ArchiveError(f"unsafe archive path: {raw!r}")
    parts = list(path.parts)
    if parts and parts[0].endswith(":"):
        raise ArchiveError(f"unsafe archive path: {raw!r}")
    if ".git" in parts:
        return ""
    try:
        "/".join(parts).encode("utf-8")
    except UnicodeEncodeError as exc:
        raise ArchiveError("archive path is not valid UTF-8") from exc
    return "/".join(parts)


def snapshot_digest(archive: str, strip_root: bool, max_files: int, max_bytes: int) -> dict:
    if max_files <= 0 or max_bytes <= 0:
        raise ArchiveError("resource limits must be positive")
    records: list[tuple[str, tarfile.TarInfo]] = []
    seen: set[str] = set()
    total = 0
    try:
        tar = tarfile.open(archive, mode="r:gz")
    except (OSError, tarfile.TarError) as exc:
        raise ArchiveError(f"cannot open gzip tar archive: {exc}") from exc
    with tar:
        members = tar.getmembers()
        if len(members) > max_files * 4:
            raise ArchiveError("archive member count exceeds safety limit")
        raw_files = []
        for member in members:
            member_name = member.name[:-1] if member.isdir() and member.name.endswith("/") else member.name
            name = normalized_name(member_name)
            if not name or member.isdir():
                continue
            if not member.isfile():
                raise ArchiveError(f"links and special archive entries are forbidden: {member.name!r}")
            raw_files.append((name, member))
        if strip_root and raw_files:
            roots = {name.split("/", 1)[0] for name, _ in raw_files}
            if len(roots) != 1 or any("/" not in name for name, _ in raw_files):
                raise ArchiveError("strip-root requires every file beneath one common top-level directory")
            root = next(iter(roots))
            raw_files = [(name[len(root) + 1:], member) for name, member in raw_files]
        for name, member in raw_files:
            if not name or name in seen:
                raise ArchiveError(f"duplicate or empty normalized path: {name!r}")
            seen.add(name)
            if len(seen) > max_files:
                raise ArchiveError("regular file count exceeds safety limit")
            total += member.size
            if member.size < 0 or total > max_bytes:
                raise ArchiveError("uncompressed archive size exceeds safety limit")
            records.append((name, member))
        digest = hashlib.sha256()
        digest.update(DOMAIN)
        for name, member in sorted(records, key=lambda item: item[0]):
            stream = tar.extractfile(member)
            if stream is None:
                raise ArchiveError(f"cannot read archive member: {name}")
            name_bytes = name.encode("utf-8")
            digest.update(len(name_bytes).to_bytes(8, "big"))
            digest.update(name_bytes)
            digest.update(member.size.to_bytes(8, "big"))
            remaining = member.size
            while remaining:
                chunk = stream.read(min(1024 * 1024, remaining))
                if not chunk:
                    raise ArchiveError(f"truncated archive member: {name}")
                digest.update(chunk)
                remaining -= len(chunk)
            if stream.read(1):
                raise ArchiveError(f"archive member size mismatch: {name}")
    return {
        "schema_version": "1.0",
        "algorithm": "sha256",
        "normalization": "fsa-source-snapshot-v1",
        "digest": "sha256:" + digest.hexdigest(),
        "regular_files": len(records),
        "uncompressed_bytes": total,
        "git_metadata_excluded": True,
        "archive_metadata_included": False,
        "source_executed": False,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", help="local gzip-compressed tar archive (.tar.gz)")
    parser.add_argument("--strip-root", action="store_true",
                        help="remove one common top-level archive directory")
    parser.add_argument("--max-files", type=int, default=DEFAULT_MAX_FILES)
    parser.add_argument("--max-bytes", type=int, default=DEFAULT_MAX_BYTES)
    args = parser.parse_args()
    try:
        result = snapshot_digest(args.archive, args.strip_root, args.max_files, args.max_bytes)
    except (ArchiveError, OSError, tarfile.TarError) as exc:
        print(f"source-archive-digest: rejected ({exc})", file=sys.stderr)
        return 1
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
