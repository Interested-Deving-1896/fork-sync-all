#!/usr/bin/env python3
"""Audit available Git history for automation assets without guessing their origin."""
from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
from pathlib import Path, PurePosixPath
from typing import Any


class ProvenanceAuditError(ValueError):
    pass


def git(root: Path, *args: str) -> str:
    result = subprocess.run(
        ["git", "-C", str(root), *args],
        check=False, capture_output=True, text=True, encoding="utf-8",
    )
    if result.returncode:
        raise ProvenanceAuditError(result.stderr.strip() or "git command failed")
    return result.stdout.strip()


def safe_repo_path(value: Any) -> str | None:
    if not isinstance(value, str) or not value or "\\" in value:
        return None
    path = PurePosixPath(value)
    if path.is_absolute() or any(part in ("", ".", "..") for part in path.parts):
        return None
    return path.as_posix()


def audit(root: Path, inventory: dict[str, Any]) -> dict[str, Any]:
    root = root.resolve()
    if git(root, "rev-parse", "--is-inside-work-tree") != "true":
        raise ProvenanceAuditError("root is not a Git worktree")
    shallow = git(root, "rev-parse", "--is-shallow-repository") == "true"
    head = git(root, "rev-parse", "HEAD")
    records: list[dict[str, Any]] = []
    seen: set[str] = set()

    for asset in inventory.get("assets", []):
        path = safe_repo_path(asset.get("path"))
        if path is None or path in seen:
            continue
        seen.add(path)
        candidate = root / path
        if candidate.is_symlink() or not candidate.is_file():
            records.append({
                "path": path, "history_state": "path-missing-or-symlink",
                "available_commit_count": 0, "earliest_observed_commit": None,
                "earliest_observed_at": None, "latest_observed_commit": None,
                "history_complete": False, "origin_classification": "unknown-or-unverified",
                "origin_claimed": False,
            })
            continue
        raw = git(root, "log", "--follow", "--format=%H%x09%cI", "--", path)
        commits: list[tuple[str, str]] = []
        for line in raw.splitlines():
            parts = line.split("\\t", 1)
            if len(parts) == 2:
                commits.append((parts[0], parts[1]))
        earliest = commits[-1] if commits else None
        latest = commits[0] if commits else None
        state = "history-available" if commits else "no-history-available"
        records.append({
            "path": path, "history_state": state,
            "available_commit_count": len(commits),
            "earliest_observed_commit": earliest[0] if earliest else None,
            "earliest_observed_at": earliest[1] if earliest else None,
            "latest_observed_commit": latest[0] if latest else None,
            "history_complete": bool(commits) and not shallow,
            "origin_classification": "unknown-or-unverified",
            "origin_claimed": False,
        })

    records.sort(key=lambda item: item["path"])
    payload = {
        "schema_version": "1.0",
        "audit_kind": "automation-asset-git-history-provenance-observation",
        "repository_head": head,
        "repository_history_shallow": shallow,
        "coverage": "partial" if shallow or any(not r["history_complete"] for r in records) else "complete-for-supplied-assets",
        "assets": records,
        "summary": {
            "asset_count": len(records),
            "history_available_count": sum(r["available_commit_count"] > 0 for r in records),
            "history_complete_count": sum(r["history_complete"] for r in records),
            "origin_claim_count": 0,
        },
        "semantics": {
            "repository_presence_is_not_authorship_proof": True,
            "commit_author_identity_is_not_authorship_proof": True,
            "earliest_observed_commit_is_not_proven_origin": True,
            "upstream_or_import_lineage_not_inferred": True,
            "secret_values_collected": False,
            "repository_modified": False,
        },
    }
    payload["report_id"] = "git-history:" + hashlib.sha256(
        json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()[:24]
    return payload


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path.cwd())
    parser.add_argument("--inventory", type=Path, required=True)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args(argv)
    try:
        inventory = json.loads(args.inventory.read_text(encoding="utf-8"))
        if not isinstance(inventory, dict):
            raise ProvenanceAuditError("inventory must be a JSON object")
        result = audit(args.root, inventory)
    except (OSError, json.JSONDecodeError, ProvenanceAuditError) as exc:
        print(f"Automation provenance audit failed: {exc}", file=sys.stderr)
        return 2
    rendered = json.dumps(result, indent=2, sort_keys=True) + "\\n"
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(rendered, encoding="utf-8")
    else:
        sys.stdout.write(rendered)
    return 1 if result["coverage"] == "partial" else 0


if __name__ == "__main__":
    raise SystemExit(main())
