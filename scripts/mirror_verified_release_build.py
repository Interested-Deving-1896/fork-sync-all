#!/usr/bin/env python3
"""Offline eligibility gate and package-manifest planner; never performs writes."""
from __future__ import annotations
import argparse
import hashlib
import json
import re
import sys
from pathlib import Path
from typing import Any

HEX40 = re.compile(r"^[0-9a-fA-F]{40}$")
HEX64 = re.compile(r"^[0-9a-f]{64}$")

def load_json(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError(f"{path}: top-level JSON value must be an object")
    return value

def object_at(value: dict[str, Any], key: str) -> dict[str, Any]:
    candidate = value.get(key)
    return candidate if isinstance(candidate, dict) else {}

def validate(evidence: dict[str, Any], policy: dict[str, Any]) -> list[str]:
    blockers: list[str] = []
    revision = evidence.get("source_revision")
    if not isinstance(revision, str) or not HEX40.fullmatch(revision):
        blockers.append("source_revision must be a full 40-character commit SHA")
        revision = ""
    if evidence.get("schema_version") != 1:
        blockers.append("unsupported evidence schema_version")
    if evidence.get("engine_id") != "agnostic-mirror-verified-release-build":
        blockers.append("wrong evidence engine_id")

    repository = object_at(evidence, "repository")
    for field in ("provider", "owner", "name", "canonical_url"):
        if not isinstance(repository.get(field), str) or not repository[field]:
            blockers.append(f"repository identity field missing: {field}")

    assembly = object_at(evidence, "assembly")
    if assembly.get("status") != "verified":
        blockers.append("source assembly is not verified")
    if assembly.get("group_id") != policy.get("required_full_pipeline_group"):
        blockers.append("assembly group does not match required full-pipeline group")
    if assembly.get("source_revision") != revision:
        blockers.append("assembly source revision mismatch")
    if not isinstance(assembly.get("assembly_sha256"), str) or not HEX64.fullmatch(assembly.get("assembly_sha256", "")):
        blockers.append("assembly_sha256 missing or invalid")

    pipeline = object_at(evidence, "full_pipeline")
    if pipeline.get("status") != "success":
        blockers.append("full-pipeline workflow group did not succeed")
    if pipeline.get("group_id") != policy.get("required_full_pipeline_group"):
        blockers.append("full-pipeline run group mismatch")
    if pipeline.get("source_revision") != revision:
        blockers.append("full-pipeline run source revision mismatch")
    if not isinstance(pipeline.get("run_id"), str) or not pipeline.get("run_id"):
        blockers.append("full-pipeline run_id missing")
    if policy.get("require_complete_stage_inventory", True) and pipeline.get("stage_inventory_complete") is not True:
        blockers.append("full-pipeline stage inventory is not complete")
    stages = pipeline.get("stages")
    if not isinstance(stages, list) or not stages:
        blockers.append("full-pipeline stage evidence is missing")
        stages = []
    seen_stages = set()
    for stage in stages:
        if not isinstance(stage, dict) or not isinstance(stage.get("id"), str) or not stage.get("id"):
            blockers.append("full-pipeline stage has no valid id")
            continue
        if stage["id"] in seen_stages:
            blockers.append(f"duplicate full-pipeline stage id: {stage['id']}")
        seen_stages.add(stage["id"])
        if stage.get("status") != "success":
            blockers.append(f"full-pipeline stage did not succeed: {stage['id']}")

    mirror = object_at(evidence, "mirror")
    if mirror.get("status") != "success":
        blockers.append("mirror run did not succeed")
    if mirror.get("source_revision") != revision:
        blockers.append("mirror source revision mismatch")
    if not isinstance(mirror.get("run_id"), str) or not mirror.get("run_id"):
        blockers.append("mirror run_id missing")
    destinations = mirror.get("destinations")
    if not isinstance(destinations, list):
        blockers.append("mirror destinations must be an array")
        destinations = []
    by_id: dict[str, dict[str, Any]] = {}
    for item in destinations:
        if isinstance(item, dict) and isinstance(item.get("id"), str):
            if item["id"] in by_id:
                blockers.append(f"duplicate mirror destination: {item['id']}")
            by_id[item["id"]] = item
    for required in policy.get("required_mirror_destinations", []):
        item = by_id.get(required)
        if not isinstance(item, dict):
            blockers.append(f"required mirror destination missing: {required}")
        else:
            if item.get("status") != "success":
                blockers.append(f"mirror destination failed: {required}")
            if item.get("revision") != revision:
                blockers.append(f"mirror destination revision mismatch: {required}")

    rust = object_at(evidence, "rust_build")
    if rust.get("status") != "success":
        blockers.append("Rust build did not succeed")
    if rust.get("source_revision") != revision:
        blockers.append("Rust build source revision mismatch")
    for field in ("build_profile", "target", "rustc_version"):
        if not isinstance(rust.get(field), str) or not rust[field]:
            blockers.append(f"Rust build field missing: {field}")
    for field in ("cargo_lock_sha256", "artifact_sha256"):
        if not isinstance(rust.get(field), str) or not HEX64.fullmatch(rust.get(field, "")):
            blockers.append(f"Rust build digest missing or invalid: {field}")
    if rust.get("locked_dependencies") is not True:
        blockers.append("Rust build did not use locked dependencies")
    if rust.get("network_accessed") is not False:
        blockers.append("Rust build was not proven network-disabled")

    trust = object_at(evidence, "trust")
    if trust.get("status") != "verified":
        blockers.append("trusted evidence verification absent")
    if not isinstance(trust.get("verifier_id"), str) or not trust.get("verifier_id"):
        blockers.append("trust verifier_id missing")
    if not isinstance(trust.get("statement_sha256"), str) or not HEX64.fullmatch(trust.get("statement_sha256", "")):
        blockers.append("trusted statement digest missing or invalid")
    return sorted(set(blockers))

def build_manifest(evidence: dict[str, Any], blockers: list[str], policy: dict[str, Any]) -> dict[str, Any]:
    repository = object_at(evidence, "repository")
    assembly = object_at(evidence, "assembly")
    pipeline = object_at(evidence, "full_pipeline")
    mirror = object_at(evidence, "mirror")
    rust = object_at(evidence, "rust_build")
    trust = object_at(evidence, "trust")
    package_policy = object_at(policy, "package")
    identity = json.dumps({
        "repository": repository.get("canonical_url"),
        "source_revision": evidence.get("source_revision"),
        "assembly_sha256": assembly.get("assembly_sha256"),
        "full_pipeline_run_id": pipeline.get("run_id"),
        "mirror_run_id": mirror.get("run_id"),
        "rust_artifact_sha256": rust.get("artifact_sha256"),
        "format": "bdfs-meta-mirror-package-v1"
    }, sort_keys=True, separators=(",", ":")).encode()
    package_id = hashlib.sha256(identity).hexdigest()
    return {
        "schema_version": 1, "format": "bdfs-meta-mirror-package-v1", "package_id": package_id,
        "namespace": package_policy.get("namespace", "Meta Mirror BDFS Blended Namespace"),
        "status": "eligible" if not blockers else "blocked",
        "repository": repository,
        "source_revision": evidence.get("source_revision"),
        "assembly_sha256": assembly.get("assembly_sha256"),
        "full_pipeline_run_id": pipeline.get("run_id"),
        "mirror_run_id": mirror.get("run_id"),
        "rust_artifact_sha256": rust.get("artifact_sha256"),
        "rust_build_profile": rust.get("build_profile"), "rust_target": rust.get("target"),
        "trust": trust, "blockers": blockers,
        "publication": {"published": False, "namespace_mutated": False, "provider_write": False},
        "merge": {"requested": False, "authorized": False}
    }

def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--evidence", required=True, type=Path)
    parser.add_argument("--policy", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    try:
        evidence, policy = load_json(args.evidence), load_json(args.policy)
        blockers = validate(evidence, policy)
        manifest = build_manifest(evidence, blockers, policy)
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(manifest, sort_keys=True, indent=2) + "\n", encoding="utf-8")
        print(json.dumps({"status": manifest["status"], "package_id": manifest["package_id"], "blockers": blockers}))
        return 0 if not blockers else 2
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

if __name__ == "__main__":
    raise SystemExit(main())
