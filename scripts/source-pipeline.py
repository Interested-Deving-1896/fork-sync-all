#!/usr/bin/env python3
"""Offline, deterministic planning for FSA source consumption and tree assembly.

No network access, credential lookup, repository writes, or execution occurs.
The consume command validates immutable source locks; assemble validates a
layout contract against that lock and emits a reviewable operation plan.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path
from typing import Any

ID = re.compile(r"^[a-z0-9][a-z0-9._-]{1,63}$")
COMMIT = re.compile(r"^(?:[0-9a-f]{40}|[0-9a-f]{64})$")
DIGEST = re.compile(r"^sha256:[0-9a-f]{64}$")
SECRET_KEYS = {"token", "password", "secret", "private_key", "access_token", "api_key"}
MODES = {"snapshot", "subtree", "submodule", "overlay"}
LICENSE_STATES = {"identified", "review_required", "restricted", "unknown"}


def load_json(path: str) -> Any:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def secret_errors(value: Any, where: str = "$") -> list[str]:
    errors: list[str] = []
    if isinstance(value, dict):
        for key, child in value.items():
            if key.lower() in SECRET_KEYS:
                errors.append(f"{where}.{key}: raw credentials are forbidden")
            errors.extend(secret_errors(child, f"{where}.{key}"))
    elif isinstance(value, list):
        for index, child in enumerate(value):
            errors.extend(secret_errors(child, f"{where}[{index}]"))
    return errors


def safe_relative_path(value: Any) -> bool:
    if not isinstance(value, str) or not value or value.startswith(("/", "\\")):
        return False
    parts = value.replace("\\", "/").split("/")
    return all(part not in {"", ".", ".."} for part in parts)


def validate_lock(lock: Any) -> list[str]:
    errors = secret_errors(lock)
    if not isinstance(lock, dict):
        return errors + ["source lock root must be an object"]
    if lock.get("schema_version") != "1.0":
        errors.append("schema_version must be '1.0'")
    if not isinstance(lock.get("lock_id"), str) or not lock["lock_id"].strip():
        errors.append("lock_id must be a non-empty string")
    sources = lock.get("sources")
    if not isinstance(sources, list) or not sources:
        return errors + ["sources must be a non-empty array"]
    seen: set[str] = set()
    for i, source in enumerate(sources):
        where = f"sources[{i}]"
        if not isinstance(source, dict):
            errors.append(f"{where} must be an object")
            continue
        sid = source.get("source_id")
        if not isinstance(sid, str) or not ID.fullmatch(sid):
            errors.append(f"{where}.source_id is invalid")
        elif sid in seen:
            errors.append(f"duplicate source_id: {sid}")
        else:
            seen.add(sid)
        if source.get("vcs") != "git":
            errors.append(f"{where}.vcs must be 'git'")
        url = source.get("url")
        if not isinstance(url, str) or not url.startswith("https://") or any(c.isspace() for c in url):
            errors.append(f"{where}.url must be an HTTPS Git URL")
        if not isinstance(source.get("ref"), str) or not source["ref"].strip():
            errors.append(f"{where}.ref must record the observed source ref")
        if not isinstance(source.get("commit"), str) or not COMMIT.fullmatch(source["commit"]):
            errors.append(f"{where}.commit must be a full 40- or 64-character immutable Git object ID")
        if not isinstance(source.get("source_digest"), str) or not DIGEST.fullmatch(source["source_digest"]):
            errors.append(f"{where}.source_digest must be a sha256:<64 lowercase hex> digest")
        license_status = source.get("license_status")
        if not isinstance(license_status, str) or license_status not in LICENSE_STATES:
            errors.append(f"{where}.license_status must explicitly record license review state")
        if "subdirectory" in source and source["subdirectory"] != "." and not safe_relative_path(source["subdirectory"]):
            errors.append(f"{where}.subdirectory must be a safe relative path")
    return errors


def validate_assembly(assembly: Any, lock: dict[str, Any]) -> list[str]:
    errors = secret_errors(assembly)
    if not isinstance(assembly, dict):
        return errors + ["assembly root must be an object"]
    if assembly.get("schema_version") != "1.0":
        errors.append("schema_version must be '1.0'")
    if not isinstance(assembly.get("assembly_id"), str) or not assembly["assembly_id"].strip():
        errors.append("assembly_id must be a non-empty string")
    target = assembly.get("target")
    if not isinstance(target, dict):
        errors.append("target must be an object")
    else:
        for field in ("repository", "branch", "layout_contract"):
            if not isinstance(target.get(field), str) or not target[field].strip():
                errors.append(f"target.{field} must be a non-empty string")
    if assembly.get("conflict_policy") not in {"reject", "manual_review"}:
        errors.append("conflict_policy must be reject or manual_review")
    locked = {s.get("source_id") for s in lock.get("sources", []) if isinstance(s, dict)}
    entries = assembly.get("entries")
    if not isinstance(entries, list) or not entries:
        return errors + ["entries must be a non-empty array"]
    destinations: dict[str, dict[str, Any]] = {}
    orders: set[int] = set()
    for i, entry in enumerate(entries):
        where = f"entries[{i}]"
        if not isinstance(entry, dict):
            errors.append(f"{where} must be an object")
            continue
        sid = entry.get("source_id")
        if not isinstance(sid, str) or sid not in locked:
            errors.append(f"{where}.source_id is not present in the source lock")
        dest = entry.get("destination")
        if not safe_relative_path(dest):
            errors.append(f"{where}.destination must be a safe relative path")
        order = entry.get("order")
        if not isinstance(order, int) or isinstance(order, bool) or order < 0:
            errors.append(f"{where}.order must be a non-negative integer")
        elif order in orders:
            errors.append(f"duplicate assembly order: {order}")
        else:
            orders.add(order)
        mode = entry.get("integration_mode")
        if not isinstance(mode, str) or mode not in MODES:
            errors.append(f"{where}.integration_mode is invalid")
        for field in ("include", "exclude"):
            patterns = entry.get(field, [])
            if not isinstance(patterns, list) or any(not isinstance(p, str) or not p.strip() for p in patterns):
                errors.append(f"{where}.{field} must be an array of non-empty glob strings")
        if safe_relative_path(dest):
            for prior_dest, prior in destinations.items():
                overlaps = (dest == prior_dest or dest.startswith(prior_dest + "/")
                            or prior_dest.startswith(dest + "/"))
                if not overlaps:
                    continue
                overlay_pair = (
                    dest == prior_dest and mode == "overlay"
                    and isinstance(entry.get("overlay_on"), str)
                    and entry.get("overlay_on") == prior.get("source_id")
                    and isinstance(order, int) and isinstance(prior.get("order"), int)
                    and order > prior["order"]
                )
                if not overlay_pair:
                    errors.append(f"destination collision or overlap: {dest} conflicts with {prior_dest}")
            destinations[dest] = entry
        if mode == "overlay":
            base_id = entry.get("overlay_on")
            if not isinstance(base_id, str) or not base_id.strip():
                errors.append(f"{where}.overlay_on is required for overlay mode")
            elif base_id == sid:
                errors.append(f"{where}.overlay_on cannot refer to the overlay source itself")
            elif not any(isinstance(other, dict) and other.get("source_id") == base_id
                         for other in entries):
                errors.append(f"{where}.overlay_on must identify another assembly source")
            else:
                base = next((other for other in entries if isinstance(other, dict)
                             and other.get("source_id") == base_id), None)
                if base is not None:
                    if base.get("destination") != dest:
                        errors.append(f"{where}.overlay_on base must use the same destination")
                    if not isinstance(order, int) or not isinstance(base.get("order"), int) or order <= base["order"]:
                        errors.append(f"{where}.overlay order must follow its base source")
    return errors


def consume_plan(lock: dict[str, Any]) -> dict[str, Any]:
    sources = sorted(lock["sources"], key=lambda s: s["source_id"])
    normalized = []
    for source in sources:
        normalized.append({
            "source_id": source["source_id"],
            "vcs": source["vcs"],
            "url": source["url"],
            "observed_ref": source["ref"],
            "immutable_commit": source["commit"],
            "source_digest": source["source_digest"],
            "license_status": source["license_status"],
            "license_expression": source.get("license_expression"),
            "subdirectory": source.get("subdirectory", "."),
        })
    canonical = json.dumps(normalized, sort_keys=True, separators=(",", ":")).encode()
    return {
        "schema_version": "1.0",
        "engine": "agnostic-reproducible-source-consumption",
        "lock_id": lock["lock_id"],
        "sources": normalized,
        "lock_digest": "sha256:" + hashlib.sha256(canonical).hexdigest(),
        "network_accessed": False,
        "credentials_accessed": False,
        "mutation_enabled": False,
        "status": "validated_lock_plan",
    }


def assembly_plan(assembly: dict[str, Any], lock: dict[str, Any]) -> dict[str, Any]:
    by_id = {s["source_id"]: s for s in lock["sources"]}
    entries = sorted(assembly["entries"], key=lambda e: (e["order"], e["source_id"]))
    planned = []
    for entry in entries:
        source = by_id[entry["source_id"]]
        planned.append({
            "source_id": entry["source_id"],
            "source_commit": source["commit"],
            "source_digest": source["source_digest"],
            "destination": entry["destination"],
            "integration_mode": entry["integration_mode"],
            "order": entry["order"],
            "include": sorted(entry.get("include", [])),
            "exclude": sorted(entry.get("exclude", [])),
            "overlay_on": entry.get("overlay_on"),
            "license_status": source["license_status"],
        })
    return {
        "schema_version": "1.0",
        "engine": "agnostic-source-tree-assembly",
        "assembly_id": assembly["assembly_id"],
        "target": assembly["target"],
        "conflict_policy": assembly["conflict_policy"],
        "source_lock_id": lock["lock_id"],
        "entries": planned,
        "execution_enabled": False,
        "repository_writes_enabled": False,
        "status": "validated_assembly_plan",
    }


def emit(document: dict[str, Any], output: str | None) -> None:
    rendered = json.dumps(document, indent=2, sort_keys=True) + "\n"
    if output:
        Path(output).write_text(rendered, encoding="utf-8")
    else:
        sys.stdout.write(rendered)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    consume = sub.add_parser("consume", help="validate and normalize an immutable source lock")
    consume.add_argument("lock")
    consume.add_argument("--output")
    assemble = sub.add_parser("assemble", help="validate a tree layout against a source lock")
    assemble.add_argument("lock")
    assemble.add_argument("assembly")
    assemble.add_argument("--output")
    args = parser.parse_args()
    try:
        lock = load_json(args.lock)
    except (OSError, json.JSONDecodeError) as exc:
        print(f"source-pipeline: cannot read source lock: {exc}", file=sys.stderr)
        return 2
    errors = validate_lock(lock)
    if errors:
        print(f"source-pipeline: source lock rejected ({len(errors)} error(s))", file=sys.stderr)
        for error in errors:
            print(f" - {error}", file=sys.stderr)
        return 1
    if args.command == "consume":
        emit(consume_plan(lock), args.output)
        return 0
    try:
        assembly = load_json(args.assembly)
    except (OSError, json.JSONDecodeError) as exc:
        print(f"source-pipeline: cannot read assembly contract: {exc}", file=sys.stderr)
        return 2
    errors = validate_assembly(assembly, lock)
    if errors:
        print(f"source-pipeline: assembly rejected ({len(errors)} error(s))", file=sys.stderr)
        for error in errors:
            print(f" - {error}", file=sys.stderr)
        return 1
    emit(assembly_plan(assembly, lock), args.output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
