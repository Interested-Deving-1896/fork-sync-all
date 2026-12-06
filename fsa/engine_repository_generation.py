"""Offline planner for deterministic standalone engine repository exports.

This module deliberately does not create repositories, write providers, or publish.
It consumes records supplied by the eventual canonical registry adapter (#1168).
"""
from __future__ import annotations

import hashlib
import json
import re
from typing import Any, Iterable

_ALLOWED_STATES = {"eligible", "pending", "blocked", "deprecated", "private", "non_exportable"}
_EXPORTABLE_STATES = {"eligible"}
_ENGINE_ID = re.compile(r"^[a-z0-9][a-z0-9._-]*$")
_REPO_NAME = re.compile(r"^[a-z0-9][a-z0-9-]*$")
_SHA = re.compile(r"^[0-9a-f]{40,64}$")
_SAFE_PATH = re.compile(r"^[A-Za-z0-9._/-]+$")


class ExportPlanError(ValueError):
    """Raised when registry input cannot be safely planned."""


def _canonical_digest(value: Any) -> str:
    encoded = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


def _required_text(record: dict[str, Any], key: str) -> str:
    value = record.get(key)
    if not isinstance(value, str) or not value.strip():
        raise ExportPlanError(f"missing or invalid {key}")
    return value.strip()


def _validate_paths(paths: Iterable[str]) -> list[str]:
    result = []
    for path in paths:
        if not isinstance(path, str) or not path or not _SAFE_PATH.fullmatch(path):
            raise ExportPlanError("invalid source path")
        parts = path.split("/")
        if path.startswith("/") or any(part in {"", ".", ".."} for part in parts):
            raise ExportPlanError("unsafe source path")
        lowered = path.lower()
        if any(token in lowered for token in (".env", "id_rsa", "id_ed25519", "credentials", "secrets/")):
            raise ExportPlanError("sensitive path is not exportable")
        result.append(path)
    if len(result) != len(set(result)):
        raise ExportPlanError("duplicate source path")
    return sorted(result)


def build_export_plan(registry_entries: Iterable[dict[str, Any]], *, source_snapshot: dict[str, Any]) -> dict[str, Any]:
    """Build a deterministic read-only plan from canonical registry records.

    The caller must pass a registry snapshot explicitly. This function neither
    discovers a guessed registry path nor treats directories as registered engines.
    """
    if not isinstance(source_snapshot, dict):
        raise ExportPlanError("source_snapshot must be an object")
    source_commit = _required_text(source_snapshot, "commit")
    if not _SHA.fullmatch(source_commit):
        raise ExportPlanError("source commit must be a full hexadecimal Git object ID")
    source_repository = _required_text(source_snapshot, "repository")
    source_ref = _required_text(source_snapshot, "ref")

    entries = list(registry_entries)
    seen_ids: set[str] = set()
    seen_names: set[str] = set()
    planned = []
    skipped = []

    for entry in entries:
        if not isinstance(entry, dict):
            raise ExportPlanError("registry entry must be an object")
        engine_id = _required_text(entry, "engine_id")
        if not _ENGINE_ID.fullmatch(engine_id) or engine_id in seen_ids:
            raise ExportPlanError("invalid or duplicate engine_id")
        seen_ids.add(engine_id)
        state = _required_text(entry, "lifecycle_state")
        if state not in _ALLOWED_STATES:
            raise ExportPlanError(f"unknown lifecycle_state for {engine_id}")
        if state not in _EXPORTABLE_STATES:
            skipped.append({"engine_id": engine_id, "reason": state})
            continue

        display_name = _required_text(entry, "display_name")
        repo_name = _required_text(entry, "repository_name").lower()
        if not _REPO_NAME.fullmatch(repo_name) or repo_name in seen_names:
            raise ExportPlanError("invalid or colliding repository_name")
        seen_names.add(repo_name)
        source_path = _required_text(entry, "source_path")
        if source_path.startswith("/") or any(p in {"", ".", ".."} for p in source_path.split("/")):
            raise ExportPlanError("unsafe engine source_path")
        license_id = _required_text(entry, "license")
        if not isinstance(entry.get("export_paths"), list):
            raise ExportPlanError("export_paths must be an explicit list")
        export_paths = _validate_paths(entry["export_paths"])
        if not export_paths:
            raise ExportPlanError("empty export_paths are not publishable")
        if "LICENSE" not in {p.rsplit("/", 1)[-1].upper() for p in export_paths}:
            raise ExportPlanError("export set must preserve a LICENSE file")

        record = {
            "engine_id": engine_id,
            "display_name": display_name,
            "repository_name": repo_name,
            "source": {
                "repository": source_repository,
                "path": source_path,
                "ref": source_ref,
                "commit": source_commit,
            },
            "license": license_id,
            "export_paths": export_paths,
            "publication": "not_authorized",
            "repository_creation": "not_requested",
            "source_of_truth": "fsa_canonical_engine_source",
        }
        record["content_manifest_digest"] = _canonical_digest(record)
        planned.append(record)

    plan = {
        "schema_version": "1.0.0",
        "mode": "offline_plan_only",
        "registry_snapshot_digest": _canonical_digest(entries),
        "source_snapshot": {
            "repository": source_repository,
            "ref": source_ref,
            "commit": source_commit,
        },
        "exports": sorted(planned, key=lambda item: item["engine_id"]),
        "skipped": sorted(skipped, key=lambda item: item["engine_id"]),
        "side_effects": "none",
        "authorization": "not_evaluated",
        "provider_writes": False,
    }
    plan["plan_digest"] = _canonical_digest(plan)
    return plan


def compare_export_digests(expected: str, observed: str) -> str:
    """Classify a standalone projection without overwriting either side."""
    if not isinstance(expected, str) or not isinstance(observed, str):
        raise ExportPlanError("digests must be strings")
    if not re.fullmatch(r"[0-9a-f]{64}", expected) or not re.fullmatch(r"[0-9a-f]{64}", observed):
        raise ExportPlanError("digests must be SHA-256 hex values")
    return "in_sync" if expected == observed else "drift_detected"
