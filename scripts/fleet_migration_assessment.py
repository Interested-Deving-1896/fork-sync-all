#!/usr/bin/env python3
"""Build a read-only, registry-derived FSA fleet migration assessment.

This command does not contact providers or consumer repositories. It reports
what the canonical template registries declare and leaves live target state
explicitly unverified.
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
VALIDATOR_PATH = ROOT / "scripts" / "validate-template-config.py"


def load_validator():
    spec = importlib.util.spec_from_file_location("fsa_template_validator", VALIDATOR_PATH)
    if spec is None or spec.loader is None:
        raise RuntimeError("unable to load canonical template config validator")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def read_yaml(path: Path, label: str, errors: list[str]) -> dict[str, Any]:
    import yaml

    try:
        with path.open(encoding="utf-8") as handle:
            value = yaml.safe_load(handle)
    except (OSError, yaml.YAMLError) as exc:
        errors.append(f"{label}: {exc}")
        return {}
    if not isinstance(value, dict):
        errors.append(f"{label}: root must be a mapping")
        return {}
    return value


def consumer_position(consumer: dict[str, Any], profile_names: set[str]) -> dict[str, Any]:
    name = str(consumer.get("name", "")).strip()
    tier = consumer.get("tier", "managed")
    disabled = consumer.get("disabled", False) is True
    profile = consumer.get("profile", "full")
    if disabled:
        state, reason = "excluded", "consumer is explicitly disabled"
    elif tier == "protected":
        state, reason = "protected", "protected tier is not a direct template writer target"
    elif tier == "delegated":
        state, reason = "delegated", "updates are owned by the declared upstream publisher"
    else:
        state, reason = "assessment_pending", "managed registry entry; live target checks not performed"

    # Deliberately project only allowlisted non-secret configuration metadata.
    return {
        "name": name,
        "tier": tier,
        "profile": profile,
        "profile_defined": profile in profile_names,
        "position": state,
        "position_reason": reason,
        "delegated_to": consumer.get("delegated_to"),
        "disabled": disabled,
        "force": consumer.get("force", False),
        "skip_osp_setup": consumer.get("skip_osp_setup", False),
        "include_paths": consumer.get("include_paths", []),
        "exclude_paths": consumer.get("exclude_paths", []),
        "target_existence": "not_checked",
        "target_access": "not_checked",
        "target_revision": "not_checked",
        "template_conformance": "not_assessed",
        "credential_reference_status": "not_assessed",
        "execution_path_status": "not_assessed",
    }


def build_report(manifest_path: Path, consumers_path: Path, source_revision: str) -> dict[str, Any]:
    validator = load_validator()
    errors: list[str] = []
    warnings: list[str] = []
    manifest = read_yaml(manifest_path, "template manifest", errors)
    consumers_data = read_yaml(consumers_path, "template consumers", errors)
    profiles = validator.validate_manifest(manifest, errors)
    consumers = validator.validate_consumers(consumers_data, profiles, errors, warnings)
    if errors:
        raise ValueError("; ".join(errors))

    profile_names = set(profiles)
    entries = [consumer_position(item, profile_names) for item in consumers]
    counts: dict[str, int] = {}
    for entry in entries:
        counts[entry["position"]] = counts.get(entry["position"], 0) + 1

    return {
        "schema_version": "1.0.0",
        "capability": "fsa.fleet-migration.registry-assessment",
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z"),
        "source_revision": source_revision or "unknown",
        "inventory_scope": "registry_only",
        "assessment_state": "partial",
        "registries": {
            "consumers": str(consumers_path.relative_to(ROOT)) if consumers_path.is_relative_to(ROOT) else str(consumers_path),
            "profiles": str(manifest_path.relative_to(ROOT)) if manifest_path.is_relative_to(ROOT) else str(manifest_path),
        },
        "coverage": {
            "registered_consumers": len(entries),
            "registered_profiles": len(profiles),
            "target_existence_checks": 0,
            "target_access_checks": 0,
            "target_revision_checks": 0,
            "live_workflow_checks": 0,
            "credential_reference_checks": 0,
            "consumer_repository_writes": 0,
            "state_counts": counts,
            "limitations": [
                "Only canonical registry declarations were read.",
                "Consumer existence, accessibility, branch state, and current revision were not checked.",
                "No provider API, workflow, credential store, or consumer repository was contacted.",
                "No propagation, mutation, merge, deletion, or cleanup was performed."
            ],
        },
        "profiles": [
            {
                "name": str(name),
                "description": profile.get("description", ""),
                "include_pattern_count": len(profile.get("include", []) or []),
                "exclude_pattern_count": len(profile.get("exclude", []) or []),
                "force_update_pattern_count": len(profile.get("force_update", []) or []),
            }
            for name, profile in sorted(profiles.items(), key=lambda item: str(item[0]))
        ],
        "consumers": entries,
        "warnings": warnings,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, default=ROOT / "config/template-manifest.yml")
    parser.add_argument("--consumers", type=Path, default=ROOT / "config/template-consumers.yml")
    parser.add_argument("--source-revision", default=os.environ.get("GITHUB_SHA", "unknown"))
    parser.add_argument("--output", type=Path, help="write JSON report to this path (default: stdout)")
    args = parser.parse_args()
    try:
        report = build_report(args.manifest, args.consumers, args.source_revision)
    except (ValueError, RuntimeError) as exc:
        print(f"fleet-migration-assessment: error: {exc}", file=sys.stderr)
        return 1
    rendered = json.dumps(report, indent=2, sort_keys=True) + "\n"
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(rendered, encoding="utf-8")
    else:
        sys.stdout.write(rendered)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
