#!/usr/bin/env python3
"""Offline verifier and content-addressed release planner for FSA Git-Source evidence."""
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

def load(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError(f"{path}: expected a JSON object")
    return value

def obj(parent: dict[str, Any], key: str) -> dict[str, Any]:
    value = parent.get(key)
    return value if isinstance(value, dict) else {}

def validate(evidence: dict[str, Any], policy: dict[str, Any]) -> list[str]:
    errors: list[str] = []
    revision = evidence.get("source_revision")
    if not isinstance(revision, str) or not HEX40.fullmatch(revision):
        errors.append("source_revision must be a full immutable commit SHA")
        revision = ""
    if evidence.get("schema_version") != 1:
        errors.append("unsupported evidence schema_version")
    if evidence.get("engine_id") != policy.get("engine_id"):
        errors.append("evidence engine_id does not match policy")
    repository = obj(evidence, "repository")
    for key in ("provider", "owner", "name", "canonical_url"):
        if not isinstance(repository.get(key), str) or not repository[key].strip():
            errors.append(f"repository identity missing: {key}")
    source = obj(evidence, "git_source")
    if source.get("status") != policy.get("required_source_status", "verified"):
        errors.append("FSA Git-Source acquisition is not verified")
    if source.get("resolved_revision") != revision:
        errors.append("Git-Source resolved revision mismatch")
    if not isinstance(source.get("source_ref"), str) or not source["source_ref"]:
        errors.append("Git-Source source_ref missing")
    if not isinstance(source.get("fetch_run_id"), str) or not source["fetch_run_id"]:
        errors.append("Git-Source fetch_run_id missing")
    if not isinstance(source.get("bundle_sha256"), str) or not HEX64.fullmatch(source.get("bundle_sha256", "")):
        errors.append("Git-Source bundle_sha256 missing or invalid")
    integrity = obj(evidence, "integrity")
    if integrity.get("status") != "verified":
        errors.append("Git object integrity verification absent")
    if integrity.get("verified_revision") != revision:
        errors.append("integrity-verified revision mismatch")
    if integrity.get("object_format") not in ("sha1", "sha256"):
        errors.append("unsupported or missing Git object format")
    validation = obj(evidence, "policy_validation")
    if validation.get("status") != "passed":
        errors.append("source policy validation did not pass")
    if validation.get("source_revision") != revision:
        errors.append("policy validation source revision mismatch")
    if not isinstance(validation.get("policy_id"), str) or not validation["policy_id"]:
        errors.append("source policy identifier missing")
    trust = obj(evidence, "trust")
    if trust.get("status") != "verified":
        errors.append("trusted evidence verification absent")
    if not isinstance(trust.get("verifier_id"), str) or not trust["verifier_id"]:
        errors.append("trusted verifier_id missing")
    if not isinstance(trust.get("statement_sha256"), str) or not HEX64.fullmatch(trust.get("statement_sha256", "")):
        errors.append("trusted statement digest missing or invalid")
    return sorted(set(errors))

def build_manifest(evidence: dict[str, Any], blockers: list[str], policy: dict[str, Any]) -> dict[str, Any]:
    repo, source = obj(evidence, "repository"), obj(evidence, "git_source")
    integrity, validation, trust = obj(evidence, "integrity"), obj(evidence, "policy_validation"), obj(evidence, "trust")
    identity = json.dumps({
        "format": policy.get("package", {}).get("format", "fsa-git-repository-release-v1"),
        "repository": repo.get("canonical_url"),
        "source_revision": evidence.get("source_revision"),
        "source_bundle_sha256": source.get("bundle_sha256"),
        "fetch_run_id": source.get("fetch_run_id"),
        "trust_statement_sha256": trust.get("statement_sha256")
    }, sort_keys=True, separators=(",", ":")).encode()
    return {
        "schema_version": 1,
        "format": policy.get("package", {}).get("format", "fsa-git-repository-release-v1"),
        "release_id": hashlib.sha256(identity).hexdigest(),
        "namespace": policy.get("package", {}).get("namespace", "FSA Verified Git Repository Releases"),
        "status": "eligible" if not blockers else "blocked",
        "repository": repo,
        "source_revision": evidence.get("source_revision"),
        "source_ref": source.get("source_ref"),
        "fetch_run_id": source.get("fetch_run_id"),
        "source_bundle_sha256": source.get("bundle_sha256"),
        "git_object_format": integrity.get("object_format"),
        "source_policy_id": validation.get("policy_id"),
        "trust": trust,
        "blockers": blockers,
        "publication": {"published": False, "provider_write": False, "namespace_mutated": False},
        "merge": {"requested": False, "authorized": False},
        "downstream": {
            "mirror_verified_release_engine": "requires-separate-full-pipeline-mirror-rust-evidence",
            "eligible_for_meta_mirror_namespace": False
        }
    }

def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--evidence", required=True, type=Path)
    parser.add_argument("--policy", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    try:
        evidence, policy = load(args.evidence), load(args.policy)
        blockers = validate(evidence, policy)
        manifest = build_manifest(evidence, blockers, policy)
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(manifest, sort_keys=True, indent=2) + "\\n", encoding="utf-8")
        print(json.dumps({"status": manifest["status"], "release_id": manifest["release_id"], "blockers": blockers}))
        return 0 if not blockers else 2
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

if __name__ == "__main__":
    raise SystemExit(main())
