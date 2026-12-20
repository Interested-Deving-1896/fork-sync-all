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
    assembly = evidence.get("assembly") if isinstance(evidence.get("assembly"), dict) else {}
    if assembly.get("status") != "verified":
        blockers.append("full-pipeline assembly is not verified")
    if assembly.get("group_id") != policy.get("required_full_pipeline_group"):
        blockers.append("assembly group does not match required full-pipeline group")
    if assembly.get("source_revision") != revision:
        blockers.append("assembly source revision mismatch")
    if not isinstance(assembly.get("assembly_sha256"), str) or not HEX64.fullmatch(assembly["assembly_sha256"]):
        blockers.append("assembly_sha256 missing or invalid")
    mirror = evidence.get("mirror") if isinstance(evidence.get("mirror"), dict) else {}
    if mirror.get("status") != "success":
        blockers.append("mirror run did not succeed")
    if mirror.get("source_revision") != revision:
        blockers.append("mirror source revision mismatch")
    if not isinstance(mirror.get("run_id"), str) or not mirror["run_id"]:
        blockers.append("mirror run_id missing")
    destinations = mirror.get("destinations")
    if not isinstance(destinations, list):
        blockers.append("mirror destinations must be an array")
        destinations = []
    by_id = {x.get("id"): x for x in destinations if isinstance(x, dict)}
    for required in policy.get("required_mirror_destinations", []):
        item = by_id.get(required)
        if not isinstance(item, dict):
            blockers.append(f"required mirror destination missing: {required}")
        else:
            if item.get("status") != "success":
                blockers.append(f"mirror destination failed: {required}")
            if item.get("revision") != revision:
                blockers.append(f"mirror destination revision mismatch: {required}")
    rust = evidence.get("rust_build") if isinstance(evidence.get("rust_build"), dict) else {}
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
    trust = evidence.get("trust") if isinstance(evidence.get("trust"), dict) else {}
    if trust.get("status") != "verified":
        blockers.append("trusted evidence verification absent")
    if not isinstance(trust.get("verifier_id"), str) or not trust.get("verifier_id"):
        blockers.append("trust verifier_id missing")
    if not isinstance(trust.get("statement_sha256"), str) or not HEX64.fullmatch(trust.get("statement_sha256", "")):
        blockers.append("trusted statement digest missing or invalid")
    return sorted(set(blockers))

def build_manifest(evidence: dict[str, Any], blockers: list[str], policy: dict[str, Any]) -> dict[str, Any]:
    assembly = evidence.get("assembly", {})
    rust = evidence.get("rust_build", {})
    identity = json.dumps({"source_revision": evidence.get("source_revision"),
        "assembly_sha256": assembly.get("assembly_sha256"),
        "rust_artifact_sha256": rust.get("artifact_sha256"),
        "format": "bdfs-meta-mirror-package-v1"}, sort_keys=True, separators=(",", ":")).encode()
    package_id = hashlib.sha256(identity).hexdigest()
    return {
        "schema_version": 1, "format": "bdfs-meta-mirror-package-v1", "package_id": package_id,
        "namespace": policy.get("package", {}).get("namespace", "Meta Mirror BDFS Blended Namespace"),
        "status": "eligible" if not blockers else "blocked",
        "source_revision": evidence.get("source_revision"),
        "assembly_sha256": assembly.get("assembly_sha256"),
        "mirror_run_id": evidence.get("mirror", {}).get("run_id"),
        "rust_artifact_sha256": rust.get("artifact_sha256"),
        "rust_build_profile": rust.get("build_profile"), "rust_target": rust.get("target"),
        "trust": evidence.get("trust"), "blockers": blockers,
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
