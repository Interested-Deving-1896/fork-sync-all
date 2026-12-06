#!/usr/bin/env python3
"""Offline, provider-neutral test-suite inventory, planning, and evidence utilities.

Discovery treats repository files as data only: it never imports modules, invokes
frameworks, shells out, or dispatches workflows. Execution is deliberately absent.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
from datetime import datetime
from pathlib import Path
from typing import Any

SCHEMA_VERSION = 1
_REVISION = re.compile(r"^(?:[0-9a-f]{40}|[0-9a-f]{64})$")
_DIGEST = re.compile(r"^[0-9a-f]{64}$")


def _valid_revision(value: Any) -> bool:
    return isinstance(value, str) and bool(_REVISION.fullmatch(value))


def _valid_timestamp(value: Any) -> bool:
    if not isinstance(value, str) or not value.strip():
        return False
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return False
    return parsed.tzinfo is not None

MANIFEST = ".fsa-test-suites.json"
SKIP_DIRS = {".git", ".hg", ".svn", ".venv", "venv", "node_modules", "__pycache__", ".tox", ".mypy_cache", ".pytest_cache"}
CANDIDATE_PARTS = {"test", "tests", "testing", "spec", "specs"}
STATUS_MAP = {
    "passed": "passed", "pass": "passed", "success": "passed",
    "failed": "failed", "failure": "failed", "error": "failed",
    "skipped": "skipped", "skip": "skipped", "blocked": "blocked",
    "pending": "pending", "queued": "pending", "running": "pending",
    "cancelled": "cancelled", "canceled": "cancelled",
    "timed_out": "timed_out", "timeout": "timed_out",
    "flaky": "flaky", "unavailable": "unavailable",
    "unsupported": "unsupported", "inconclusive": "inconclusive",
    "stale": "stale", "partial": "partial",
}


class ContractError(ValueError):
    """Input does not satisfy the engine's conservative contract."""


def canonical_json(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def digest(value: Any) -> str:
    return hashlib.sha256(canonical_json(value).encode("utf-8")).hexdigest()


def _read_manifest(path: Path) -> list[dict[str, Any]]:
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise ContractError(f"cannot read suite manifest {path}: {exc}") from exc
    if not isinstance(payload, dict) or payload.get("schema_version") != SCHEMA_VERSION:
        raise ContractError(f"unsupported manifest contract in {path}")
    suites = payload.get("suites")
    if not isinstance(suites, list):
        raise ContractError(f"manifest suites must be an array: {path}")
    result = []
    for entry in suites:
        if not isinstance(entry, dict) or not isinstance(entry.get("id"), str) or not entry["id"]:
            raise ContractError(f"each manifest suite requires a non-empty id: {path}")
        result.append({**entry, "provenance": "declared", "manifest": path.as_posix()})
    return result


def discover(root: str | Path, revision: str) -> dict[str, Any]:
    """Inventory declarations and conservative path candidates; never execute content."""
    base = Path(root).resolve()
    if not base.is_dir():
        raise ContractError("root must be an existing directory")
    if not _valid_revision(revision):
        raise ContractError("source revision must be an immutable 40- or 64-character hexadecimal commit ID")
    declared: list[dict[str, Any]] = []
    candidates: list[dict[str, Any]] = []
    manifests: list[str] = []
    visited = 0
    for current, dirs, names in os.walk(base, followlinks=False):
        dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS and not (Path(current) / d).is_symlink())
        visited += 1
        current_path = Path(current)
        if MANIFEST in names:
            manifest = current_path / MANIFEST
            manifests.append(manifest.relative_to(base).as_posix())
            declared.extend(_read_manifest(manifest))
        for name in sorted(names):
            p = current_path / name
            if p.is_symlink() or not p.is_file():
                continue
            rel = p.relative_to(base).as_posix()
            parts = {part.lower() for part in Path(rel).parts[:-1]}
            filename = name.lower()
            if parts.intersection(CANDIDATE_PARTS) or filename.startswith(("test_", "test.", "spec_")) or filename.endswith((".test.js", ".spec.js", ".test.ts", ".spec.ts")):
                candidates.append({
                    "id": "candidate:" + rel, "path": rel, "provenance": "inferred",
                    "discovery_state": "candidate_only", "framework": None, "invocation": None,
                    "execution_allowed": False,
                    "reason": "path convention only; framework, command, ownership, and side effects are unverified",
                })
    declared.sort(key=lambda x: (x["id"], x.get("manifest", "")))
    candidates.sort(key=lambda x: x["path"])
    ids = [x["id"] for x in declared]
    if len(ids) != len(set(ids)):
        raise ContractError("duplicate declared suite IDs across manifests")
    return {
        "schema_version": SCHEMA_VERSION, "repository_revision": revision, "root_label": ".",
        "discovery": {"mode": "read_only", "directories_visited": visited, "manifests": manifests,
                      "manifest_count": len(manifests), "declared_count": len(declared),
                      "candidate_count": len(candidates), "coverage": "partial",
                      "coverage_reasons": ["path heuristics are not authoritative",
                          "nested build-system and workflow relationships are not inferred",
                          "symlink targets and ignored directories are not traversed"]},
        "declared_suites": declared, "inferred_candidates": candidates, "execution": "none",
    }


def build_plan(inventory: dict[str, Any], *, head_sha: str, base_sha: str | None = None,
               requested_ids: list[str] | None = None, target: dict[str, Any] | None = None) -> dict[str, Any]:
    if not isinstance(inventory, dict) or inventory.get("schema_version") != SCHEMA_VERSION:
        raise ContractError("inventory schema_version must be 1")
    if not _valid_revision(head_sha):
        raise ContractError("head_sha must be an immutable 40- or 64-character hexadecimal commit ID")
    if base_sha is not None and not _valid_revision(base_sha):
        raise ContractError("base_sha must be an immutable 40- or 64-character hexadecimal commit ID when supplied")
    declared = inventory.get("declared_suites")
    if not isinstance(declared, list):
        raise ContractError("declared_suites must be an array")
    by_id = {s["id"]: s for s in declared if isinstance(s, dict) and isinstance(s.get("id"), str)}
    if len(by_id) != len(declared):
        raise ContractError("declared suite IDs are malformed or duplicated")
    selected = sorted(set(requested_ids if requested_ids is not None else by_id.keys()))
    unknown = sorted(set(selected) - set(by_id))
    entries = []
    for suite_id in selected:
        if suite_id in unknown:
            entries.append({"suite_id": suite_id, "selection": "excluded", "status": "unknown",
                            "reason": "suite is not an authoritative declaration"})
            continue
        suite = by_id[suite_id]
        reasons = []
        if suite.get("enabled") is False:
            reasons.append("suite is explicitly disabled")
        if not isinstance(suite.get("invocation"), dict):
            reasons.append("no structured invocation contract is declared")
        if not isinstance(suite.get("owner"), str) or not suite.get("owner"):
            reasons.append("suite owner is unknown")
        if suite.get("side_effect_class") not in {"read_only", "isolated", "mutating", "unknown"}:
            reasons.append("side-effect class is missing or unsupported")
        if suite.get("side_effect_class") in {"mutating", "unknown"}:
            reasons.append("side effects are not eligible for offline execution")
        entries.append({
            "suite_id": suite_id, "selection": "included" if not reasons else "excluded",
            "status": "planned" if not reasons else "blocked", "reason": reasons,
            "provenance": suite.get("provenance", "unknown"), "owner": suite.get("owner"),
            "path": suite.get("path"), "framework": suite.get("framework"),
            "invocation": suite.get("invocation") if not reasons else None,
            "prerequisites": suite.get("prerequisites", []), "target_matrix": suite.get("target_matrix", []),
            "resource_class": suite.get("resource_class", "unknown"),
            "timeout_seconds": suite.get("timeout_seconds"),
            "side_effect_class": suite.get("side_effect_class", "unknown"),
        })
    payload = {
        "schema_version": SCHEMA_VERSION, "repository_revision": inventory.get("repository_revision"),
        "base_sha": base_sha, "head_sha": head_sha, "inventory_coverage": inventory.get("discovery", {}).get("coverage", "unknown"),
        "coverage_reasons": inventory.get("discovery", {}).get("coverage_reasons", []),
        "target": target or {}, "selection": entries, "unknown_requested_ids": unknown,
        "execution": "none", "read_only": True,
    }
    payload["plan_digest"] = digest(payload)
    payload["plan_id"] = "plan:" + payload["plan_digest"]
    return payload


def normalize_result(raw: dict[str, Any], *, expected_head_sha: str, expected_plan_digest: str) -> dict[str, Any]:
    if not isinstance(raw, dict):
        raise ContractError("result must be an object")
    if not _valid_revision(expected_head_sha):
        raise ContractError("expected_head_sha must be an immutable commit ID")
    if not isinstance(expected_plan_digest, str) or not _DIGEST.fullmatch(expected_plan_digest):
        raise ContractError("expected_plan_digest must be a SHA-256 digest")
    for key, expected in (("head_sha", expected_head_sha), ("plan_digest", expected_plan_digest)):
        if not isinstance(raw.get(key), str) or raw[key] != expected:
            raise ContractError(f"result {key} does not match the expected immutable plan")
    native = raw.get("native_status")
    if not isinstance(native, str) or not native.strip():
        raise ContractError("native_status is required")
    status = STATUS_MAP.get(native.strip().lower(), "unknown")
    normalized = {
        "schema_version": SCHEMA_VERSION, "suite_id": raw.get("suite_id"), "test_id": raw.get("test_id"),
        "status": status, "native_status": native, "head_sha": expected_head_sha,
        "plan_digest": expected_plan_digest, "runner": raw.get("runner", {"kind": "unknown"}),
        "environment": raw.get("environment", {}), "target": raw.get("target", {}),
        "attempt": raw.get("attempt", 1), "started_at": raw.get("started_at"), "ended_at": raw.get("ended_at"),
        "artifact_digests": raw.get("artifact_digests", []), "provenance": raw.get("provenance", "unverified"),
        "redaction": raw.get("redaction", "unknown"), "execution": "not_performed_by_normalizer",
    }
    if not isinstance(normalized["suite_id"], str) or not normalized["suite_id"]:
        raise ContractError("suite_id is required")
    if not isinstance(normalized["attempt"], int) or isinstance(normalized["attempt"], bool) or normalized["attempt"] < 1:
        raise ContractError("attempt must be a positive integer")
    if not isinstance(normalized["artifact_digests"], list) or any(
        not isinstance(item, str) or not _DIGEST.fullmatch(item) for item in normalized["artifact_digests"]
    ):
        raise ContractError("artifact_digests must contain only lowercase SHA-256 digests")
    return normalized


def validate_evidence(result: dict[str, Any], *, expected_head_sha: str,
                      expected_plan_digest: str, expected_suite_id: str) -> dict[str, Any]:
    reasons = []
    if not _valid_revision(expected_head_sha): reasons.append("expected head SHA is not an immutable commit ID")
    if not isinstance(expected_plan_digest, str) or not _DIGEST.fullmatch(expected_plan_digest):
        reasons.append("expected plan digest is not a SHA-256 digest")
    if not isinstance(result, dict):
        reasons.append("result must be an object")
        result = {}
    if result.get("schema_version") != SCHEMA_VERSION:
        reasons.append("unsupported result schema version")
    if result.get("head_sha") != expected_head_sha: reasons.append("head SHA mismatch")
    if result.get("plan_digest") != expected_plan_digest: reasons.append("plan digest mismatch")
    if result.get("suite_id") != expected_suite_id: reasons.append("suite identity mismatch")
    status = result.get("status")
    if status not in STATUS_MAP.values(): reasons.append("unrecognized normalized status")
    if status != "passed": reasons.append("result is not a positive passed outcome")
    native = result.get("native_status")
    if not isinstance(native, str) or STATUS_MAP.get(native.strip().lower(), "unknown") != status:
        reasons.append("native and normalized statuses are inconsistent")
    runner = result.get("runner")
    if not isinstance(runner, dict) or not any(
        isinstance(runner.get(key), str) and runner[key].strip() and runner[key].lower() != "unknown"
        for key in ("kind", "name", "id")
    ):
        reasons.append("runner identity is missing or unknown")
    for key, description in (("environment", "environment"), ("target", "target")):
        value = result.get(key)
        if not isinstance(value, dict) or not value:
            reasons.append(f"{description} identity is missing or unknown")
    for key in ("started_at", "ended_at"):
        if not isinstance(result.get(key), str) or not result[key].strip():
            reasons.append(f"{key} timestamp is missing")
    attempt = result.get("attempt")
    if not isinstance(attempt, int) or isinstance(attempt, bool) or attempt < 1:
        reasons.append("attempt must be a positive integer")
    if result.get("provenance") != "verified": reasons.append("result provenance is not verified")
    if result.get("redaction") != "verified": reasons.append("artifact/log redaction is not verified")
    started = result.get("started_at")
    ended = result.get("ended_at")
    if not _valid_timestamp(started) or not _valid_timestamp(ended):
        reasons.append("start/end timestamps must be timezone-aware ISO-8601 values")
    else:
        start_dt = datetime.fromisoformat(started.replace("Z", "+00:00"))
        end_dt = datetime.fromisoformat(ended.replace("Z", "+00:00"))
        if end_dt < start_dt: reasons.append("ended_at precedes started_at")
    artifact_digests = result.get("artifact_digests", [])
    if not isinstance(artifact_digests, list) or any(
        not isinstance(item, str) or not _DIGEST.fullmatch(item) for item in artifact_digests
    ):
        reasons.append("artifact digests are malformed")
    return {"schema_version": SCHEMA_VERSION, "valid": not reasons,
            "readiness": "passed" if not reasons else "not_passed", "reasons": reasons,
            "head_sha": expected_head_sha, "plan_digest": expected_plan_digest,
            "suite_id": expected_suite_id, "execution": "none"}


def _load(path: str) -> Any:
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise ContractError(f"cannot read JSON input {path}: {exc}") from exc


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    d = sub.add_parser("discover", help="read-only suite inventory")
    d.add_argument("--root", default="."); d.add_argument("--revision", required=True); d.add_argument("--output")
    p = sub.add_parser("plan", help="deterministic, non-executing plan")
    p.add_argument("--inventory", required=True); p.add_argument("--head-sha", required=True)
    p.add_argument("--base-sha"); p.add_argument("--suite-id", action="append"); p.add_argument("--output")
    n = sub.add_parser("normalize", help="normalize a supplied result fixture")
    n.add_argument("--input", required=True); n.add_argument("--head-sha", required=True); n.add_argument("--plan-digest", required=True)
    v = sub.add_parser("validate-evidence", help="validate normalized evidence")
    v.add_argument("--input", required=True); v.add_argument("--head-sha", required=True)
    v.add_argument("--plan-digest", required=True); v.add_argument("--suite-id", required=True)
    args = parser.parse_args(argv)
    try:
        if args.command == "discover": result = discover(args.root, args.revision)
        elif args.command == "plan":
            result = build_plan(_load(args.inventory), head_sha=args.head_sha, base_sha=args.base_sha, requested_ids=args.suite_id)
        elif args.command == "normalize":
            result = normalize_result(_load(args.input), expected_head_sha=args.head_sha, expected_plan_digest=args.plan_digest)
        else:
            result = validate_evidence(_load(args.input), expected_head_sha=args.head_sha,
                                       expected_plan_digest=args.plan_digest, expected_suite_id=args.suite_id)
        rendered = json.dumps(result, indent=2, sort_keys=True) + "\n"
        if getattr(args, "output", None): Path(args.output).write_text(rendered, encoding="utf-8")
        else: sys.stdout.write(rendered)
        return 0
    except (ContractError, OSError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
