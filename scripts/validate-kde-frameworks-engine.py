#!/usr/bin/env python3
"""Validate the FSA KDE Frameworks lifecycle manifest without external dependencies."""
from __future__ import annotations

import json
import sys
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "config" / "kde-frameworks-engine.json"
SCHEMA = ROOT / "schemas" / "kde-frameworks-engine.schema.json"


def validate(data: object) -> list[str]:
    """Return validation errors; malformed nested values must never crash validation."""
    errors: list[str] = []
    if not isinstance(data, dict):
        return ["manifest root must be an object"]

    required = {
        "schema_version", "engine", "status", "execution_mode", "backend",
        "origins", "release_policy", "compatibility_lanes", "migration",
        "targets", "lifecycle_stages", "authorization", "evidence",
    }
    missing = sorted(required - data.keys())
    extra = sorted(data.keys() - required)
    if missing:
        errors.append(f"missing top-level keys: {', '.join(missing)}")
    if extra:
        errors.append(f"unknown top-level keys: {', '.join(extra)}")

    expected = {
        "schema_version": "1.0",
        "engine": "kde-frameworks-lifecycle",
        "status": "design-only",
        "execution_mode": "plan-only",
    }
    for key, value in expected.items():
        if data.get(key) != value:
            errors.append(f"{key} must be {value!r} for the initial safe profile")

    backend = data.get("backend")
    if not isinstance(backend, dict):
        errors.append("backend must be an object")
    else:
        if backend.get("provider") != "kport":
            errors.append("backend.provider must be 'kport'")
        if not isinstance(backend.get("repository"), str) or not backend["repository"].strip():
            errors.append("backend.repository must be a non-empty string")
        if backend.get("ref_policy") != "immutable-per-run":
            errors.append("backend.ref_policy must be 'immutable-per-run'")

    origins = data.get("origins")
    origin_keys = {"qt", "kde_frameworks", "plasma", "kde_gear"}
    if not isinstance(origins, dict):
        errors.append("origins must be an object")
    else:
        for key in sorted(origin_keys):
            value = origins.get(key)
            parsed = urlparse(value) if isinstance(value, str) else None
            if parsed is None or parsed.scheme != "https" or not parsed.netloc:
                errors.append(f"origins.{key} must be an HTTPS URL")

    policy = data.get("release_policy")
    if not isinstance(policy, dict):
        errors.append("release_policy must be an object")
    else:
        if policy.get("selector") != "latest-verified":
            errors.append("release_policy.selector must be 'latest-verified'")
        channels = policy.get("channels")
        if not isinstance(channels, list) or not all(isinstance(x, str) for x in channels):
            errors.append("release_policy.channels must be an array of strings")
        elif not {"stable", "beta", "unstable"}.issubset(channels):
            errors.append("release_policy.channels must include stable, beta and unstable")
        for key in (
            "require_immutable_source_refs", "require_dependency_lock",
            "require_source_integrity_evidence", "promote_compatible_release_set_atomically",
        ):
            if policy.get(key) is not True:
                errors.append(f"release_policy.{key} must be true")

    lanes = data.get("compatibility_lanes")
    if not isinstance(lanes, list):
        errors.append("compatibility_lanes must be an array")
    else:
        lane_ids = {
            item.get("id") for item in lanes
            if isinstance(item, dict) and isinstance(item.get("id"), str)
        }
        if not {"legacy-qt5-kf5", "current-qt6-kf6"}.issubset(lane_ids):
            errors.append("compatibility_lanes must preserve both legacy Qt5/KF5 and current Qt6/KF6 lanes")

    migration = data.get("migration")
    if not isinstance(migration, dict):
        errors.append("migration must be an object")
    else:
        if migration.get("mode") not in {"report-only", "report-and-patch"}:
            errors.append("initial migration mode must be report-only or report-and-patch")
        for key in ("automatic_upstream_commits", "automatic_merges", "live_system_upgrade"):
            if migration.get(key) is not False:
                errors.append(f"migration.{key} must be false")
        if migration.get("require_human_review") is not True:
            errors.append("migration.require_human_review must be true")

    targets = data.get("targets")
    if not isinstance(targets, list) or not targets:
        errors.append("targets must be a non-empty array")
    else:
        for index, target in enumerate(targets):
            if not isinstance(target, dict):
                errors.append(f"targets[{index}] must be an object")
                continue
            target_id = target.get("id")
            if not isinstance(target_id, str) or not target_id.strip():
                errors.append(f"targets[{index}].id must be a non-empty string")
            if not isinstance(target.get("architecture"), str) or not target["architecture"].strip():
                errors.append(f"target {target_id!r} must identify an architecture")
            if target.get("enabled") is not False or target.get("qualification") != "not-run":
                errors.append(f"target {target_id!r} must remain disabled and not-run until qualified")

    stages = data.get("lifecycle_stages")
    if not isinstance(stages, list) or not all(isinstance(x, str) for x in stages) or "plan" not in stages:
        errors.append("lifecycle_stages must be an array of strings including plan")

    auth = data.get("authorization")
    if not isinstance(auth, dict):
        errors.append("authorization must be an object")
    else:
        if auth.get("default") != "read-only":
            errors.append("authorization.default must be read-only")
        for key in (
            "require_global_authorization_gate_for_mutations",
            "publication_requires_separate_approval",
            "deployment_requires_separate_approval",
        ):
            if auth.get(key) is not True:
                errors.append(f"authorization.{key} must be true")
        if auth.get("signing_keys_accessible_to_engine") is not False:
            errors.append("signing keys must not be directly accessible to the engine")

    evidence = data.get("evidence")
    if not isinstance(evidence, list) or not evidence or not all(isinstance(x, str) and x.strip() for x in evidence):
        errors.append("evidence must be a non-empty array of non-empty strings")
    return errors


def main() -> int:
    try:
        data = json.loads(MANIFEST.read_text(encoding="utf-8"))
        # Parse the schema file as JSON so a corrupt schema cannot silently ship.
        json.loads(SCHEMA.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        print(f"manifest/schema read error: {exc}", file=sys.stderr)
        return 2
    errors = validate(data)
    if errors:
        for error in errors:
            print(f"ERROR: {error}", file=sys.stderr)
        return 1
    print("KDE Frameworks lifecycle manifest: valid (design-only / plan-only)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
