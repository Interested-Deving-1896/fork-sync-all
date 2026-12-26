#!/usr/bin/env python3
"""Read-only, relationship-aware planner for FSA repository tree normalization.

This tool inventories a checkout and emits a deterministic migration proposal.
It never writes, moves, deletes, commits, pushes, or rewrites Git history.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import stat
import subprocess
import sys
from pathlib import Path, PurePosixPath

RELATIONSHIPS = {
    "fsa_managed",
    "fsa_mirrored",
    "fsa_imported",
    "fsa_template_consumer",
}
READ_ONLY_RELATIONSHIPS = {"fsa_mirrored", "fsa_imported"}
EXCLUDED_DIRS = {".git", ".hg", ".svn"}


def safe_relative(value: str, field: str) -> str:
    if (
        not isinstance(value, str)
        or not value
        or "\\" in value
        or value.startswith("/")
        or re.match(r"^[A-Za-z]:", value)
    ):
        raise ValueError(f"{field} must be a non-empty POSIX relative path")
    raw_parts = value.split("/")
    if any(part in {"", ".", ".."} for part in raw_parts):
        raise ValueError(f"{field} must stay inside the repository")
    path = PurePosixPath(value)
    if path.is_absolute() or path.as_posix() != value:
        raise ValueError(f"{field} must use a canonical POSIX relative path")
    return path.as_posix()


def git_tree_entries(root: Path, commit: str, expected_tree: str) -> dict[str, dict]:
    """Return Git object identity for the exact repository root and commit."""
    def git(*args: str) -> str:
        result = subprocess.run(
            ["git", "-C", str(root), *args],
            check=True,
            capture_output=True,
            text=True,
        )
        return result.stdout.strip()

    try:
        top_level = Path(git("rev-parse", "--show-toplevel")).resolve(strict=True)
        if top_level != root.resolve(strict=True):
            raise ValueError("--root must be the Git repository top-level directory")
        head_commit = git("rev-parse", "HEAD")
        if head_commit.lower() != commit.lower():
            raise ValueError("--base-commit must match the checked-out HEAD")
        worktree_status = git("status", "--porcelain", "--untracked-files=all")
        if worktree_status:
            raise ValueError(
                "working tree must be clean of tracked modifications and untracked files "
                "when base_commit/base_tree are supplied"
            )
        actual_tree = git("rev-parse", f"{commit}^{{tree}}")
        if actual_tree.lower() != expected_tree.lower():
            raise ValueError("base_tree does not match the supplied base_commit")
        raw = subprocess.run(
            ["git", "-C", str(root), "ls-tree", "-r", "-z", commit],
            check=True,
            capture_output=True,
        ).stdout
    except (OSError, subprocess.CalledProcessError) as exc:
        raise ValueError(f"cannot inspect base Git tree: {exc}") from exc

    entries = {}
    for item in raw.split(bytes([0])):
        if not item:
            continue
        header, separator, raw_path = item.partition(bytes([9]))
        if not separator:
            raise ValueError("unexpected git ls-tree record without path separator")
        mode, object_type, object_sha = header.decode("ascii").split()
        path = os.fsdecode(raw_path)
        entries[path] = {
            "git_mode": mode,
            "git_object_type": object_type,
            "git_object_sha": object_sha,
        }
    return entries


def inventory(root: Path, git_entries: dict[str, dict] | None = None) -> list[dict]:
    records = []
    has_git_binding = git_entries is not None
    git_entries = git_entries or {}
    root = root.resolve(strict=True)
    for current, dirs, files in os.walk(root, topdown=True, followlinks=False):
        # os.walk lists symlinked directories in dirs even when it does not
        # follow them. Record each link, then prune it from traversal.
        symlink_dirs = sorted(
            name for name in dirs
            if name not in EXCLUDED_DIRS and (Path(current) / name).is_symlink()
        )
        submodule_dirs = sorted(
            name for name in dirs
            if git_entries.get((Path(current) / name).relative_to(root).as_posix(), {}).get("git_mode") == "160000"
        )
        for name in symlink_dirs:
            path = Path(current) / name
            rel = path.relative_to(root).as_posix()
            info = path.lstat()
            records.append({
                "path": rel,
                "kind": "symlink",
                "mode": format(stat.S_IMODE(info.st_mode), "04o"),
                "sha256": hashlib.sha256(os.readlink(path).encode("utf-8")).hexdigest(),
                "size": info.st_size,
                **git_entries.get(rel, {}),
                **({"tracked_in_base": rel in git_entries} if has_git_binding else {}),
            })
        for name in submodule_dirs:
            rel = (Path(current) / name).relative_to(root).as_posix()
            records.append({
                "path": rel,
                "kind": "submodule",
                "mode": "160000",
                "sha256": None,
                "size": None,
                **git_entries[rel],
                **({"tracked_in_base": rel in git_entries} if has_git_binding else {}),
            })
        dirs[:] = sorted(
            d for d in dirs
            if d not in EXCLUDED_DIRS and d not in symlink_dirs and d not in submodule_dirs
        )
        for name in sorted(files):
            path = Path(current) / name
            rel = path.relative_to(root).as_posix()
            info = path.lstat()
            mode = stat.S_IMODE(info.st_mode)
            if stat.S_ISLNK(info.st_mode):
                kind = "symlink"
                digest = hashlib.sha256(os.readlink(path).encode("utf-8")).hexdigest()
            elif stat.S_ISREG(info.st_mode):
                kind = "file"
                h = hashlib.sha256()
                with path.open("rb") as stream:
                    prefix = stream.read(200)
                    h.update(prefix)
                    is_lfs_pointer = prefix.startswith(b"version https://git-lfs.github.com/spec/v1")
                    for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                        h.update(chunk)
                digest = h.hexdigest()
            else:
                kind = "special"
                digest = None
            records.append({
                "path": rel,
                "kind": kind,
                "mode": format(mode, "04o"),
                "sha256": digest,
                "size": info.st_size,
                "git_lfs_pointer": is_lfs_pointer if kind == "file" else False,
                **git_entries.get(rel, {}),
                **({"tracked_in_base": rel in git_entries} if has_git_binding else {}),
            })
    return sorted(records, key=lambda item: item["path"])


def load_mappings(path: Path | None, relationship: str) -> list[dict]:
    if path is None:
        return []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"cannot read mapping file: {exc}") from exc
    if not isinstance(data, dict) or data.get("schema_version") != "1.0":
        raise ValueError("mapping file schema_version must be '1.0'")
    entries = data.get("mappings")
    if not isinstance(entries, list):
        raise ValueError("mapping file must contain a mappings array")
    seen_sources, seen_destinations, result = set(), set(), []
    for index, entry in enumerate(entries):
        if not isinstance(entry, dict):
            raise ValueError(f"mapping {index} must be an object")
        source = safe_relative(entry.get("source"), f"mapping {index} source")
        destination = safe_relative(entry.get("destination"), f"mapping {index} destination")
        scopes = entry.get("relationships")
        if not isinstance(scopes, list) or not scopes or any(item not in RELATIONSHIPS for item in scopes):
            raise ValueError(f"mapping {index} has invalid relationships")
        if source in seen_sources or destination in seen_destinations:
            raise ValueError("mapping sources and destinations must be unique")
        seen_sources.add(source)
        seen_destinations.add(destination)
        ownership = entry.get("ownership")
        if relationship == "fsa_managed" and ownership != "fsa_managed":
            continue
        if relationship == "fsa_template_consumer" and ownership != "fsa_template":
            continue
        if relationship in scopes:
            result.append({"source": source, "destination": destination, "ownership": ownership, "relationships": sorted(scopes)})
    return sorted(result, key=lambda item: (item["source"], item["destination"]))


def build_plan(
    root: Path,
    relationship: str,
    mappings: list[dict],
    base_commit: str | None = None,
    base_tree: str | None = None,
) -> dict:
    if relationship not in RELATIONSHIPS:
        raise ValueError(f"unknown relationship: {relationship}")
    if (base_commit is None) != (base_tree is None):
        raise ValueError("base_commit and base_tree must be supplied together")
    for label, value in (("base_commit", base_commit), ("base_tree", base_tree)):
        if value is not None and not re.fullmatch(r"[0-9a-fA-F]{40}", value):
            raise ValueError(f"{label} must be a 40-character Git SHA")
    git_entries = (
        git_tree_entries(root, base_commit, base_tree)
        if base_commit is not None and base_tree is not None
        else None
    )
    files = inventory(root, git_entries)
    by_path = {item["path"]: item for item in files}
    inventory_digest = hashlib.sha256(
        json.dumps(files, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()
    folded_paths: dict[str, list[str]] = {}
    for item in files:
        folded_paths.setdefault(item["path"].casefold(), []).append(item["path"])
    casefold_collisions = [
        sorted(paths) for paths in folded_paths.values() if len(paths) > 1
    ]
    proposals = []
    seen_sources, seen_destinations = set(), set()
    for index, mapping in enumerate(mappings):
        if not isinstance(mapping, dict):
            raise ValueError(f"mapping {index} must be an object")
        # Enforce relationship scope and ownership at the policy boundary even
        # when callers bypass load_mappings() and supply in-memory mappings.
        scopes = mapping.get("relationships")
        if (
            not isinstance(scopes, list)
            or not scopes
            or any(item not in RELATIONSHIPS for item in scopes)
        ):
            raise ValueError(f"mapping {index} has invalid relationships")
        if relationship not in scopes:
            continue
        if relationship == "fsa_managed" and mapping.get("ownership") != "fsa_managed":
            continue
        if relationship == "fsa_template_consumer" and mapping.get("ownership") != "fsa_template":
            continue
        source = safe_relative(mapping.get("source"), f"mapping {index} source")
        destination = safe_relative(mapping.get("destination"), f"mapping {index} destination")
        if source in seen_sources or destination in seen_destinations:
            raise ValueError("mapping sources and destinations must be unique")
        seen_sources.add(source)
        seen_destinations.add(destination)
        if source == destination:
            status = "already_aligned" if source in by_path else "missing_source"
        elif source not in by_path:
            status = "missing_source"
        elif destination in by_path:
            # Report collisions for read-only relationships too; this never
            # grants permission to mutate a mirror or imported repository.
            status = "collision"
        elif relationship in READ_ONLY_RELATIONSHIPS:
            status = "inspection_only"
        else:
            status = "move_candidate"
        proposals.append({
            **mapping,
            "status": status,
            "source_record": by_path.get(source),
            "destination_record": by_path.get(destination),
            "mutation_permitted_by_planner": False,
        })
    policy = {
        "fsa_managed": "explicit FSA-owned mappings may be staged for review; unknown paths remain untouched",
        "fsa_mirrored": "inspect canonical source only; never write directly to downstream mirrors",
        "fsa_imported": "preserve upstream tree and provenance; inspection only",
        "fsa_template_consumer": "only explicitly FSA-template-owned mappings are candidates; consumer-owned paths remain untouched",
    }[relationship]
    return {
        "schema_version": "1.0",
        "planner": "fsa-layout-reconciliation",
        "planner_version": "0.1.0",
        "relationship": relationship,
        "root": str(root.resolve()),
        "base": {"commit": base_commit, "tree": base_tree} if base_commit else None,
        "inventory_digest_sha256": inventory_digest,
        "policy": policy,
        "inventory_count": len(files),
        "inventory": files,
        "path_collisions": sorted(casefold_collisions),
        "mapping_count": len(proposals),
        "proposals": proposals,
        "summary": {
            "move_candidates": sum(p["status"] == "move_candidate" for p in proposals),
            "collisions": sum(p["status"] == "collision" for p in proposals),
            "missing_sources": sum(p["status"] == "missing_source" for p in proposals),
            "inspection_only": sum(p["status"] == "inspection_only" for p in proposals),
            "already_aligned": sum(p["status"] == "already_aligned" for p in proposals),
            "casefold_path_collisions": len(casefold_collisions),
        },
        "safety": {
            "read_only": True,
            "writes_performed": False,
            "history_rewritten": False,
            "unknown_paths_preserved": True,
            "target_only_paths_deleted": False,
            "requires_review_and_authorization_before_staging": True,
        },
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, required=True, help="repository checkout to inventory")
    parser.add_argument("--relationship", required=True, choices=sorted(RELATIONSHIPS))
    parser.add_argument("--mapping-file", type=Path, help="optional reviewed JSON path-mapping contract")
    parser.add_argument("--base-commit", help="40-character Git commit SHA for the checkout")
    parser.add_argument("--base-tree", help="40-character Git tree SHA for the checkout")
    parser.add_argument("--output", type=Path, help="write plan JSON to this path; default stdout")
    args = parser.parse_args()
    try:
        mappings = load_mappings(args.mapping_file, args.relationship)
        plan = build_plan(
            args.root,
            args.relationship,
            mappings,
            base_commit=args.base_commit,
            base_tree=args.base_tree,
        )
    except (OSError, ValueError) as exc:
        print(f"fsa-layout-reconciliation: {exc}", file=sys.stderr)
        return 2
    rendered = json.dumps(plan, indent=2, sort_keys=True) + "\n"
    if args.output:
        args.output.write_text(rendered, encoding="utf-8")
    else:
        sys.stdout.write(rendered)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
