#!/usr/bin/env python3
"""Read-only Git history inventory and synchronization planner.

No network fetch/push, ref updates, pruning, or history rewrites are performed.
Only local read-only Git inspection commands are executed for inventory.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
from pathlib import Path
from typing import Any

SCHEMA_VERSION = "1.0"


class EngineError(Exception):
    pass


def git(repo: str, *args: str) -> str:
    try:
        proc = subprocess.run(
            ["git", "-C", repo, *args], check=True,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            text=True, encoding="utf-8", timeout=60,
        )
    except (OSError, subprocess.CalledProcessError, subprocess.TimeoutExpired) as exc:
        detail = getattr(exc, "stderr", "") or str(exc)
        raise EngineError(f"git inspection failed: {detail.strip()}") from exc
    return proc.stdout


def inventory(repo: str) -> dict[str, Any]:
    root = git(repo, "rev-parse", "--show-toplevel").strip()
    bare = git(repo, "rev-parse", "--is-bare-repository").strip() == "true"
    shallow = git(repo, "rev-parse", "--is-shallow-repository").strip() == "true"
    object_format = git(repo, "rev-parse", "--show-object-format").strip()
    raw_refs = git(repo, "for-each-ref", "--format=%(refname)%09%(objectname)%09%(objecttype)%09%(*objectname)")
    refs = []
    for line in raw_refs.splitlines():
        fields = line.split("\t")
        if len(fields) < 3:
            continue
        refs.append({
            "name": fields[0], "sha": fields[1], "object_type": fields[2],
            "peeled_sha": fields[3] if len(fields) > 3 and fields[3] else None,
        })
    refs.sort(key=lambda item: item["name"])
    graph = {}
    for line in git(repo, "rev-list", "--all", "--parents").splitlines():
        fields = line.split()
        if fields:
            graph[fields[0]] = fields[1:]
    payload = {
        "schema_version": SCHEMA_VERSION, "repository": str(Path(root).resolve()),
        "bare": bare, "shallow": shallow, "object_format": object_format,
        "refs": refs, "commit_graph": graph,
        "coverage": {"refs": "verified", "commit_graph": "verified", "object_payloads": "not_checked",
                     "lfs": "not_checked", "submodules": "not_checked", "notes": "not_checked",
                     "signatures": "not_checked"},
    }
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()
    payload["history_digest"] = hashlib.sha256(canonical).hexdigest()
    return payload


def load_inventory(path: str) -> dict[str, Any]:
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise EngineError(f"cannot read inventory {path}: {exc}") from exc
    if data.get("schema_version") != SCHEMA_VERSION:
        raise EngineError(f"unsupported inventory schema in {path}")
    if not isinstance(data.get("refs"), list) or not isinstance(data.get("commit_graph"), dict):
        raise EngineError(f"invalid inventory structure in {path}")
    return data


def plan(source: dict[str, Any], destination: dict[str, Any], policy: dict[str, Any]) -> dict[str, Any]:
    if policy.get("dry_run") is not True or policy.get("apply") is not False:
        raise EngineError("plan-only implementation requires dry_run=true and apply=false")
    if policy.get("allow_non_fast_forward", False) or policy.get("allow_delete_refs", False):
        raise EngineError("non-fast-forward updates and ref deletion are unsupported")
    if source.get("object_format") != destination.get("object_format"):
        return {"schema_version": SCHEMA_VERSION, "status": "manual_review",
                "reason": "object_format_mismatch", "operations": []}
    src = {r["name"]: r for r in source["refs"]}
    dst = {r["name"]: r for r in destination["refs"]}
    src_graph, dst_graph = source["commit_graph"], destination["commit_graph"]
    operations = []
    for name in sorted(set(src) | set(dst)):
        s, d = src.get(name), dst.get(name)
        base = {"ref": name, "source_sha": s["sha"] if s else None,
                "expected_old_sha": d["sha"] if d else None}
        if not (name.startswith("refs/heads/") or name.startswith("refs/tags/")):
            operations.append({**base, "action": "manual_review", "reason": "ref_namespace_not_allowlisted"})
        elif s is None:
            operations.append({**base, "action": "manual_review", "reason": "destination_only_ref_preserved"})
        elif d is None:
            allowed = policy.get("allow_create_tags", False) if name.startswith("refs/tags/") else policy.get("allow_create_refs", False)
            operations.append({**base, "action": "create" if allowed else "manual_review", "reason": "source_only_ref"})
        elif s["sha"] == d["sha"] and s.get("peeled_sha") == d.get("peeled_sha"):
            operations.append({**base, "action": "no_op", "reason": "identical_ref_target"})
        elif name.startswith("refs/tags/"):
            operations.append({**base, "action": "conflict", "reason": "existing_tag_is_immutable_by_default"})
        elif source.get("shallow") or destination.get("shallow"):
            operations.append({**base, "action": "manual_review", "reason": "shallow_history_prevents_complete_ancestry_verification"})
        elif d["sha"] in src_graph:
            operations.append({**base, "action": "fast_forward", "reason": "destination_head_is_ancestor_of_source"})
        elif s["sha"] in dst_graph:
            operations.append({**base, "action": "no_op", "reason": "destination_is_ahead_of_source"})
        elif s["sha"] in src_graph and d["sha"] in dst_graph:
            operations.append({**base, "action": "conflict", "reason": "divergent_or_unrelated_history"})
        else:
            operations.append({**base, "action": "manual_review", "reason": "ancestry_not_proven_by_inventory"})
    actions = {item["action"] for item in operations}
    incomplete = bool(source.get("shallow") or destination.get("shallow"))
    status = "conflict" if "conflict" in actions else "manual_review" if "manual_review" in actions or incomplete else "planned"
    return {
        "schema_version": SCHEMA_VERSION, "status": status, "mode": "read_only_plan",
        "dry_run": True, "apply": False,
        "source_digest": source.get("history_digest"), "destination_digest": destination.get("history_digest"),
        "source_shallow": source.get("shallow"), "destination_shallow": destination.get("shallow"),
        "object_format": source.get("object_format"),
        "history_verification": "incomplete_shallow_history" if incomplete else "commit_graph_only",
        "coverage": {"source": source.get("coverage", {}), "destination": destination.get("coverage", {})},
        "operations": operations,
        "safety": {"network_transport_performed": False, "remote_refs_mutated": False,
                   "refs_deleted": False, "history_rewritten": False},
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    inv = sub.add_parser("inventory")
    inv.add_argument("--repo", required=True)
    inv.add_argument("--output")
    pl = sub.add_parser("plan")
    pl.add_argument("--source", required=True)
    pl.add_argument("--destination", required=True)
    pl.add_argument("--policy", required=True)
    pl.add_argument("--output")
    args = parser.parse_args()
    try:
        if args.command == "inventory":
            result = inventory(args.repo)
        else:
            policy = json.loads(Path(args.policy).read_text(encoding="utf-8"))
            result = plan(load_inventory(args.source), load_inventory(args.destination), policy)
        rendered = json.dumps(result, indent=2, sort_keys=True) + "\n"
        if args.output:
            Path(args.output).write_text(rendered, encoding="utf-8")
        else:
            sys.stdout.write(rendered)
        return 0
    except (EngineError, OSError, json.JSONDecodeError) as exc:
        print(f"git-history-sync-plan: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
