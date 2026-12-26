#!/usr/bin/env python3
"""Compare three supplied Git tree inventories without mutating repositories.

The tool is deliberately offline. It never fetches provider state, guesses a
missing baseline, or attributes a change to a template run without evidence.
Tree files are JSON objects with an "entries" mapping of repository-relative
paths to {blob_sha, mode, type} records.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

ROLES = ("pre_template", "post_first_template_run", "current_live")
PAIRS = (
    ("pre_to_post", "pre_template", "post_first_template_run"),
    ("post_to_current", "post_first_template_run", "current_live"),
    ("pre_to_current", "pre_template", "current_live"),
)
DISPOSITIONS = {
    "preexisting_consumer_owned", "introduced_by_first_template_run",
    "introduced_by_later_template_run", "changed_by_consumer_after_template",
    "deleted_after_template", "renamed_or_moved",
    "shared_or_conflicted_ownership", "not_template_related",
    "unknown_insufficient_evidence",
}


def load_json(path: str) -> Any:
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"cannot read JSON {path!r}: {exc}") from exc


def validate_manifest(data: Any) -> list[str]:
    errors: list[str] = []
    if not isinstance(data, dict):
        return ["manifest root must be an object"]
    if data.get("schema_version") != "1.0.0":
        errors.append("schema_version must be '1.0.0'")
    repo = data.get("repository")
    if not isinstance(repo, dict) or not all(
        isinstance(repo.get(k), str) and repo[k].strip()
        for k in ("platform", "host", "immutable_id", "canonical_name")
    ):
        errors.append("repository must include platform, host, immutable_id, and canonical_name")
    snapshots = data.get("snapshots")
    if not isinstance(snapshots, dict):
        errors.append("snapshots must be an object")
    else:
        for role in ROLES:
            snap = snapshots.get(role)
            if not isinstance(snap, dict) or snap.get("role") != role:
                errors.append(f"snapshots.{role} must declare matching role")
                continue
            if snap.get("status") not in {"captured", "reconstructed", "unavailable", "unknown"}:
                errors.append(f"snapshots.{role}.status is invalid")
            if snap.get("status") in {"unavailable", "unknown"} and not (
                isinstance(snap.get("unknown_reason"), str) and snap["unknown_reason"].strip()
            ):
                errors.append(f"snapshots.{role} requires unknown_reason when unavailable/unknown")
            if snap.get("status") in {"captured", "reconstructed"}:
                if not isinstance(snap.get("commit_sha"), str) or not snap["commit_sha"].strip():
                    errors.append(f"snapshots.{role} requires commit_sha")
                if not isinstance(snap.get("tree_sha"), str) or not snap["tree_sha"].strip():
                    errors.append(f"snapshots.{role} requires tree_sha")
                if snap.get("complete") is not True:
                    errors.append(f"snapshots.{role} must be complete before it can be compared")
    return errors


def load_tree(path: str) -> dict[str, dict[str, str]]:
    raw = load_json(path)
    entries = raw.get("entries") if isinstance(raw, dict) else None
    if not isinstance(entries, dict):
        raise ValueError(f"tree {path!r} must contain an entries object")
    clean: dict[str, dict[str, str]] = {}
    for name, entry in entries.items():
        if not isinstance(name, str) or not name or name.startswith("/") or ".." in Path(name).parts:
            raise ValueError(f"unsafe repository path in {path!r}: {name!r}")
        if not isinstance(entry, dict):
            raise ValueError(f"tree entry {name!r} must be an object")
        blob, mode, kind = entry.get("blob_sha"), entry.get("mode"), entry.get("type", "blob")
        if not isinstance(blob, str) or not blob.strip() or not isinstance(mode, str) or not mode.strip():
            raise ValueError(f"tree entry {name!r} requires blob_sha and mode")
        if kind not in {"blob", "commit", "tree"}:
            raise ValueError(f"tree entry {name!r} has invalid type")
        clean[name] = {"blob_sha": blob, "mode": mode, "type": kind}
    return clean


def pair_diff(left: dict[str, dict[str, str]], right: dict[str, dict[str, str]]) -> dict[str, int]:
    paths = set(left) | set(right)
    added = deleted = modified = 0
    for path in paths:
        a, b = left.get(path), right.get(path)
        if a is None:
            added += 1
        elif b is None:
            deleted += 1
        elif a != b:
            modified += 1
    return {"compared_paths": len(paths), "added": added, "modified": modified, "deleted": deleted, "renamed": 0}


def audit(manifest: dict[str, Any], trees: dict[str, dict[str, dict[str, str]]]) -> dict[str, Any]:
    snapshots = manifest["snapshots"]
    usable = all(
        snapshots[role].get("status") in {"captured", "reconstructed"}
        and snapshots[role].get("complete") is True
        and snapshots[role].get("history_shallow") is not True
        and snapshots[role].get("history_rewritten") is not True
        for role in ROLES
    )
    comparisons: dict[str, Any] = {}
    for label, left_role, right_role in PAIRS:
        if usable:
            comparisons[label] = {
                "status": "complete", **pair_diff(trees[left_role], trees[right_role]),
                "evidence": [f"supplied tree inventory: {left_role}", f"supplied tree inventory: {right_role}"],
            }
        else:
            comparisons[label] = {
                "status": "unknown", "compared_paths": 0, "added": 0,
                "modified": 0, "deleted": 0, "renamed": 0, "evidence": [],
                "unknown_reason": "one or more snapshots are unavailable, incomplete, shallow, or rewritten",
            }

    paths = sorted(set().union(*(set(trees[r]) for r in ROLES)))
    supplied = {
        item["path"]: item for item in manifest.get("path_dispositions", [])
        if isinstance(item, dict) and isinstance(item.get("path"), str)
    }
    dispositions = []
    for path in paths:
        claim = supplied.get(path, {})
        disposition, evidence = claim.get("disposition"), claim.get("evidence", [])
        # Tree differences alone do not prove ownership or template attribution.
        if not usable or disposition not in DISPOSITIONS or disposition == "unknown_insufficient_evidence" or not (
            isinstance(evidence, list) and evidence and all(isinstance(x, str) and x.strip() for x in evidence)
        ):
            disposition, evidence = "unknown_insufficient_evidence", []
        dispositions.append({
            "path": path, "disposition": disposition,
            "pre_blob_sha": trees["pre_template"].get(path, {}).get("blob_sha"),
            "post_blob_sha": trees["post_first_template_run"].get(path, {}).get("blob_sha"),
            "current_blob_sha": trees["current_live"].get(path, {}).get("blob_sha"),
            "evidence": evidence,
            "notes": "Disposition requires independent provenance evidence; tree comparison alone is not ownership proof."
            if disposition == "unknown_insufficient_evidence" else claim.get("notes", ""),
        })

    result = dict(manifest)
    result["comparisons"], result["path_dispositions"] = comparisons, dispositions
    result["audit_result"] = {
        "status": "complete" if usable else "unknown",
        "execution_enabled": False, "mutations_performed": False,
        "path_count": len(paths),
        "unknown_disposition_count": sum(x["disposition"] == "unknown_insufficient_evidence" for x in dispositions),
    }
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", help="Snapshot-set manifest JSON")
    for role in ROLES:
        parser.add_argument("--" + role.replace("_", "-"), required=False, dest=role,
                            help=f"Tree inventory JSON for {role}")
    parser.add_argument("--output", help="Write report JSON to this path (default: stdout)")
    args = parser.parse_args()
    try:
        manifest = load_json(args.manifest)
        errors = validate_manifest(manifest)
        if errors:
            raise ValueError("; ".join(errors))
        snapshots = manifest["snapshots"]
        usable = all(
            snapshots[role].get("status") in {"captured", "reconstructed"}
            and snapshots[role].get("complete") is True
            and snapshots[role].get("history_shallow") is not True
            and snapshots[role].get("history_rewritten") is not True
            for role in ROLES
        )
        if usable:
            missing = [role for role in ROLES if not getattr(args, role)]
            if missing:
                raise ValueError(
                    "complete snapshots require tree inventories for: " + ", ".join(missing)
                )
            trees = {role: load_tree(getattr(args, role)) for role in ROLES}
        else:
            # In an unknown/incomplete historical set, supplied partial trees
            # cannot define a trustworthy comparison universe. Ignore them and
            # emit unknown comparisons with no path-level claims.
            trees = {role: {} for role in ROLES}
        report = audit(manifest, trees)
        rendered = json.dumps(report, indent=2, sort_keys=True) + "\n"
        if args.output:
            Path(args.output).write_text(rendered, encoding="utf-8")
        else:
            sys.stdout.write(rendered)
    except (ValueError, KeyError, TypeError) as exc:
        print(f"fsa-three-way-audit: rejected: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
