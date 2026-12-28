#!/usr/bin/env python3
"""Offline gate for converting a flushed FSA Git-Source release into Rust-Git-Source evidence."""
from __future__ import annotations
import argparse, hashlib, json, re, sys
from pathlib import Path
from typing import Any

HEX40 = re.compile(r"^[0-9a-fA-F]{40}$")
HEX64 = re.compile(r"^[0-9a-f]{64}$")
REQUIRED_PHASES = (
    "source_phase", "content_phase", "readme_finish_phase", "enrichment_phase",
    "source_mirror_phase", "mirror_phase", "gitlab_mirror_phase", "reconcile_phase",
    "post_reconcile_phase", "publish_phase", "deploy_phase", "finalize",
)

def load(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError(f"{path}: expected a JSON object")
    return value

def obj(parent: dict[str, Any], key: str) -> dict[str, Any]:
    value = parent.get(key)
    return value if isinstance(value, dict) else {}

def validate(e: dict[str, Any], policy: dict[str, Any]) -> list[str]:
    errors: list[str] = []
    source = obj(e, "git_repository_release")
    if source.get("format") != "fsa-git-repository-release-v1" or source.get("status") != "eligible":
        errors.append("eligible FSA Git-Source release manifest is required")
    revision = source.get("source_revision")
    if not isinstance(revision, str) or not HEX40.fullmatch(revision):
        errors.append("source release must bind a full immutable commit SHA")
    if not isinstance(source.get("release_id"), str) or not HEX64.fullmatch(source.get("release_id", "")):
        errors.append("source release content identity is missing or invalid")
    flush = obj(e, "full_pipeline_flush")
    if flush.get("workflow_name") != "Full Chain Flush":
        errors.append("evidence is not from the FSA Full Chain Flush workflow")
    if flush.get("conclusion") != "success":
        errors.append("Full Chain Flush did not conclude successfully")
    if flush.get("execution_mode") != "live":
        errors.append("only a completed live Full Chain Flush qualifies; plan/rehearsal is not release evidence")
    if not isinstance(flush.get("run_id"), (str, int)) or not str(flush.get("run_id", "")).strip():
        errors.append("Full Chain Flush run_id is missing")
    if flush.get("source_revision") != revision:
        errors.append("Full Chain Flush source revision does not match Git-Source release")
    flush_repo = obj(flush, "repository")
    source_repo = obj(source, "repository")
    if flush_repo.get("canonical_url") != source_repo.get("canonical_url"):
        errors.append("Full Chain Flush repository identity does not match Git-Source release")
    phases = obj(flush, "phase_results")
    for phase in REQUIRED_PHASES:
        if phases.get(phase) != "success":
            errors.append(f"Full Chain Flush phase did not succeed: {phase}")
    if flush.get("phase_inventory_complete") is not True:
        errors.append("Full Chain Flush stage inventory is not attested complete")
    rust = obj(e, "rust_build")
    if rust.get("status") != "success":
        errors.append("project-specific Rust build did not succeed")
    if rust.get("source_revision") != revision:
        errors.append("Rust build source revision mismatch")
    for key in ("adapter_id", "toolchain", "target"):
        if not isinstance(rust.get(key), str) or not rust[key].strip():
            errors.append(f"Rust build metadata missing: {key}")
    for key in ("cargo_lock_sha256", "artifact_sha256"):
        if not isinstance(rust.get(key), str) or not HEX64.fullmatch(rust.get(key, "")):
            errors.append(f"Rust build digest missing or invalid: {key}")
    if rust.get("locked") is not True or rust.get("network_disabled") is not True:
        errors.append("Rust build must be locked and network-disabled")
    trust = obj(e, "trust")
    if trust.get("status") != "verified" or not isinstance(trust.get("verifier_id"), str) or not trust.get("verifier_id"):
        errors.append("trusted verification statement is required")
    if not isinstance(trust.get("statement_sha256"), str) or not HEX64.fullmatch(trust.get("statement_sha256", "")):
        errors.append("trusted verification statement digest is missing or invalid")
    return sorted(set(errors))

def build_manifest(e: dict[str, Any], blockers: list[str], policy: dict[str, Any]) -> dict[str, Any]:
    source, flush, rust, trust = (obj(e, k) for k in ("git_repository_release", "full_pipeline_flush", "rust_build", "trust"))
    repo = obj(source, "repository")
    flush_repo = obj(flush, "repository")
    identity = json.dumps({
        "format": policy.get("package_format", "fsa-rust-git-source-v1"),
        "repository": repo.get("canonical_url"),
        "source_revision": source.get("source_revision"),
        "source_release_id": source.get("release_id"),
        "full_pipeline_flush_run_id": str(flush.get("run_id", "")),
        "rust_artifact_sha256": rust.get("artifact_sha256"),
        "cargo_lock_sha256": rust.get("cargo_lock_sha256"),
    }, sort_keys=True, separators=(",", ":")).encode()
    return {
        "schema_version": 1,
        "format": policy.get("package_format", "fsa-rust-git-source-v1"),
        "package_id": hashlib.sha256(identity).hexdigest(),
        "status": "eligible" if not blockers else "blocked",
        "repository": {key: repo.get(key) for key in ("provider", "owner", "name", "canonical_url")},
        "source_revision": source.get("source_revision"),
        "source_release_id": source.get("release_id"),
        "source_bundle_sha256": source.get("source_bundle_sha256"),
        "full_pipeline_flush": {
            "workflow_name": flush.get("workflow_name"),
            "run_id": str(flush.get("run_id", "")),
            "run_attempt": str(flush.get("run_attempt", "1")),
            "source_revision": flush.get("source_revision"),
            "conclusion": flush.get("conclusion"),
            "execution_mode": flush.get("execution_mode"),
            "phase_inventory_complete": flush.get("phase_inventory_complete"),
            "repository": flush_repo,
            "phase_results": obj(flush, "phase_results"),
        },
        "rust": {
            "adapter_id": rust.get("adapter_id"),
            "toolchain": rust.get("toolchain"),
            "target": rust.get("target"),
            "cargo_lock_sha256": rust.get("cargo_lock_sha256"),
            "artifact_sha256": rust.get("artifact_sha256"),
            "locked": rust.get("locked"),
            "network_disabled": rust.get("network_disabled"),
        },
        "trust": {key: trust.get(key) for key in ("status", "verifier_id", "statement_sha256")},
        "blockers": blockers,
        "publication": {"published": False, "provider_write": False, "namespace_mutated": False},
        "merge": {"requested": False, "authorized": False},
        "downstream": {"bdfs_blended_namespace_git_source": "eligible" if not blockers else "blocked"},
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
        args.output.write_text(json.dumps(manifest, sort_keys=True, indent=2) + "\n", encoding="utf-8")
        print(json.dumps({"status": manifest["status"], "package_id": manifest["package_id"], "blockers": blockers}))
        return 0 if not blockers else 2
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

if __name__ == "__main__":
    raise SystemExit(main())
