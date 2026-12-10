#!/usr/bin/env python3
"""Read-only source baseline builder and comparator for a local Git working copy."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
from pathlib import Path

SCHEMA_VERSION = "1.0"
SENSITIVE_PATTERNS = (
    re.compile(r"(^|/)\.env($|\.)", re.IGNORECASE),
    re.compile(r"(^|/)(credentials?|secrets?|tokens?)(\.|$)", re.IGNORECASE),
    re.compile(r"(^|/)(id_rsa|id_ed25519)(\.|$)", re.IGNORECASE),
    re.compile(r"\.(pem|key|p12|pfx|keystore)$", re.IGNORECASE),
)
LFS_POINTER = b"version https://git-lfs.github.com/spec/v1"


def canonical_json(value: object) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("utf-8")


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def git(root: Path, *args: str) -> bytes:
    result = subprocess.run(["git", "-C", str(root), *args], check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    return result.stdout


def sensitive_path(path: str) -> bool:
    return any(pattern.search(path) for pattern in SENSITIVE_PATTERNS)


def build_baseline(root: Path) -> dict:
    root = root.resolve()
    commit = git(root, "rev-parse", "HEAD").decode("ascii").strip()
    records = git(root, "ls-tree", "-rz", "--full-tree", "HEAD").split(b"\0")
    entries = []
    reasons = []
    # The manifest binds content observations to HEAD. If tracked files or the
    # index differ from HEAD, retain the observation but never call it complete.
    if git(root, "status", "--porcelain", "--untracked-files=no"):
        reasons.append("tracked_worktree_or_index_differs_from_head")
    seen = set()
    for record in records:
        if not record:
            continue
        try:
            metadata, raw_path = record.split(b"\t", 1)
            mode_b, object_type_b, object_id_b = metadata.split(b" ", 2)
            path = os.fsdecode(raw_path)
            mode = mode_b.decode("ascii")
            object_id = object_id_b.decode("ascii")
            object_type = object_type_b.decode("ascii")
        except (ValueError, UnicodeDecodeError):
            reasons.append("unparseable_git_index_record")
            continue
        if path in seen:
            continue
        seen.add(path)
        if sensitive_path(path):
            entries.append({"path": path, "kind": "sensitive_excluded", "mode": mode, "exclusion_reason": "sensitive_path_pattern"})
            # Exclusion is deliberate, but the source contents were not observed.
            # Preserve that uncertainty in the manifest-level completeness state.
            reasons.append("sensitive_path_content_excluded:" + path)
            continue
        if object_type == "commit" or mode == "160000":
            entries.append({"path": path, "kind": "submodule", "mode": mode, "git_object_id": object_id})
            continue
        try:
            if object_type != "blob":
                entries.append({"path": path, "kind": "unavailable", "mode": mode})
                reasons.append("tracked_object_type_unsupported:" + path)
                continue
            # Read immutable bytes from the exact HEAD tree object. This avoids
            # index/worktree races and never follows filesystem symlinks.
            data = git(root, "cat-file", "blob", object_id)
            if mode == "120000":
                entries.append({"path": path, "kind": "symlink", "mode": mode, "size_bytes": len(data), "sha256": sha256(data)})
            elif mode in ("100644", "100755"):
                entry = {"path": path, "kind": "file", "mode": mode, "size_bytes": len(data), "sha256": sha256(data)}
                if data.startswith(LFS_POINTER):
                    entry["kind"] = "lfs_pointer"
                    reasons.append("git_lfs_object_not_materialized:" + path)
                entries.append(entry)
            else:
                entries.append({"path": path, "kind": "unavailable", "mode": mode})
                reasons.append("tracked_path_unavailable_or_unsupported:" + path)
        except (OSError, subprocess.CalledProcessError):
            entries.append({"path": path, "kind": "unavailable", "mode": mode})
            reasons.append("tracked_object_read_failed:" + path)
    entries.sort(key=lambda item: item["path"])
    manifest = {
        "schema_version": SCHEMA_VERSION,
        "repository": {"commit_sha": commit},
        "source_scope": "git_head_tree_objects",
        "complete": not reasons,
        "entries": entries,
        "incompleteness_reasons": sorted(set(reasons)),
    }
    manifest["manifest_digest"] = sha256(canonical_json(manifest))
    return manifest


def verify_manifest(manifest: dict) -> bool:
    claimed = manifest.get("manifest_digest")
    payload = {key: value for key, value in manifest.items() if key != "manifest_digest"}
    return isinstance(claimed, str) and claimed == sha256(canonical_json(payload))


def compare_baselines(before: dict, after: dict) -> dict:
    if not verify_manifest(before) or not verify_manifest(after):
        raise ValueError("baseline digest verification failed")
    old = {item["path"]: item for item in before.get("entries", [])}
    new = {item["path"]: item for item in after.get("entries", [])}
    changes = []
    unobservable_kinds = {"sensitive_excluded", "lfs_pointer", "unavailable"}
    for path in sorted(set(old) | set(new)):
        if path not in old:
            status = "added"
        elif path not in new:
            status = "removed"
        elif old[path].get("kind") in unobservable_kinds or new[path].get("kind") in unobservable_kinds:
            # Presence is known, but content equality cannot be established.
            status = "unverified"
        elif old[path] == new[path]:
            status = "unchanged"
        else:
            status = "modified"
        changes.append({"path": path, "status": status})
    complete = bool(before.get("complete")) and bool(after.get("complete"))
    return {
        "schema_version": SCHEMA_VERSION,
        "complete": complete,
        "status": "complete" if complete else "incomplete",
        "before_digest": before["manifest_digest"],
        "after_digest": after["manifest_digest"],
        "changes": changes,
    }


def load_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(value: dict, output: str | None) -> None:
    rendered = json.dumps(value, indent=2, sort_keys=True) + "\n"
    if output:
        Path(output).write_text(rendered, encoding="utf-8")
    else:
        sys.stdout.write(rendered)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    build = sub.add_parser("build", help="build a read-only baseline from the HEAD commit tree")
    build.add_argument("--root", default=".")
    build.add_argument("--output")
    compare = sub.add_parser("compare", help="compare two previously generated baseline manifests")
    compare.add_argument("before")
    compare.add_argument("after")
    compare.add_argument("--output")
    args = parser.parse_args()
    try:
        if args.command == "build":
            result = build_baseline(Path(args.root))
        else:
            result = compare_baselines(load_json(Path(args.before)), load_json(Path(args.after)))
        write_json(result, args.output)
        return 0
    except (OSError, subprocess.CalledProcessError, ValueError, json.JSONDecodeError) as exc:
        print("source-baseline: " + str(exc), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
