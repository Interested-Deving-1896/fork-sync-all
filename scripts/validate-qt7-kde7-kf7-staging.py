#!/usr/bin/env python3
"""Validate the disabled-by-default Qt7/KDE7/KF7 staging contract."""
import json
import sys
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "config" / "qt7-kde7-kf7-staging.json"
SCHEMA = ROOT / "schemas" / "qt7-kde7-kf7-staging.schema.json"

def validate(data):
    errors = []
    if not isinstance(data, dict):
        return ["manifest root must be an object"]
    if data.get("engine") != "qt7-kde7-kf7-staging":
        errors.append("unexpected engine identifier")
    if data.get("status") != "design-only" or data.get("execution_mode") != "plan-only":
        errors.append("initial profile must remain design-only and plan-only")
    backend = data.get("backend", {})
    if backend.get("provider") != "kport" or backend.get("ref_policy") != "immutable-per-run":
        errors.append("KPort backend must pin immutable refs per run")
    projects = data.get("projects", {})
    for name in ("qt", "kde_frameworks", "plasma"):
        project = projects.get(name, {})
        parsed = urlparse(str(project.get("origin", "")))
        if parsed.scheme != "https" or not parsed.netloc or project.get("major") != 7:
            errors.append(f"{name} must define an HTTPS origin and major 7")
    policy = data.get("release_policy", {})
    for key in ("discover_existing_upstream_refs_only", "require_immutable_source_refs", "require_dependency_lock", "require_source_integrity_evidence"):
        if policy.get(key) is not True:
            errors.append(f"release_policy.{key} must be true")
    if policy.get("allow_synthetic_versions_or_dates") is not False:
        errors.append("synthetic versions and dates must be prohibited")
    isolation = data.get("isolation", {})
    if isolation.get("lane") != "experimental-qt7-kde7-kf7":
        errors.append("experimental lane identifier is required")
    if not {"legacy-qt5-kf5", "current-qt6-kf6"}.issubset(set(isolation.get("isolated_from", []))):
        errors.append("experimental lane must be isolated from both existing lanes")
    for key in ("separate_recipes_caches_build_outputs_and_staging",):
        if isolation.get(key) is not True:
            errors.append(f"isolation.{key} must be true")
    for key in ("production_repository_write", "stable_package_replacement", "live_system_upgrade"):
        if isolation.get(key) is not False:
            errors.append(f"isolation.{key} must be false")
    staging = data.get("staging", {})
    if staging.get("enabled") is not False or staging.get("quarantine_only") is not True:
        errors.append("staging must remain disabled and quarantine-only")
    for key in ("promotion_requires_human_review", "publication_requires_separate_approval", "deployment_requires_separate_approval"):
        if staging.get(key) is not True:
            errors.append(f"staging.{key} must be true")
    auth = data.get("authorization", {})
    if auth.get("default") != "read-only" or auth.get("require_global_authorization_gate_for_mutations") is not True:
        errors.append("read-only default and Global Authorization Gate are mandatory")
    if auth.get("signing_keys_accessible_to_engine") is not False or auth.get("upstream_writes") is not False:
        errors.append("engine must not access signing keys or write upstream")
    if not data.get("evidence"):
        errors.append("evidence requirements must be non-empty")
    return errors

def main():
    try:
        data = json.loads(MANIFEST.read_text(encoding="utf-8"))
        json.loads(SCHEMA.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        print(f"manifest/schema read error: {exc}", file=sys.stderr)
        return 2
    errors = validate(data)
    if errors:
        for error in errors:
            print(f"ERROR: {error}", file=sys.stderr)
        return 1
    print("Qt7/KDE7/KF7 staging manifest: valid (design-only / plan-only / disabled)")
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
