#!/usr/bin/env python3
"""Fail-closed offline planner for verified committed/merged README refreshes."""
from __future__ import annotations
import argparse
import fnmatch
import hashlib
import json
import re
from pathlib import Path
from typing import Any

SCHEMA_VERSION = 1
SUCCESS_STATES = {"success", "succeeded", "passed"}

class InputError(ValueError):
    pass

def _obj(value: Any, name: str) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise InputError(f"{name} must be an object")
    return value

def _nonempty(value: Any, name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise InputError(f"{name} must be a non-empty string")
    return value.strip()

def _block(reason: str, details: dict[str, Any] | None = None) -> dict[str, Any]:
    return {"eligible": False, "decision": "blocked", "reasons": [reason],
            "details": details or {}, "dispatch": "not_dispatched"}

def evaluate(evidence: dict[str, Any], policy: dict[str, Any]) -> dict[str, Any]:
    """Return a deterministic plan decision. Never performs provider I/O."""
    _obj(evidence, "evidence")
    _obj(policy, "policy")
    if evidence.get("schema_version") != SCHEMA_VERSION:
        return _block("unsupported_evidence_schema")
    if policy.get("schema_version") != SCHEMA_VERSION:
        return _block("unsupported_policy_schema")
    change = _obj(evidence.get("change"), "change")
    verification = _obj(evidence.get("verification"), "verification")
    profile_id_input = evidence.get("docs_profile_id")
    mode = change.get("mode")
    if mode not in {"committed_green", "merged_green"}:
        return _block("unsupported_trigger_mode")
    profiles = policy.get("profiles")
    if not isinstance(profiles, dict) or not isinstance(profile_id_input, str) or profile_id_input not in profiles:
        return _block("documentation_profile_not_allowlisted")
    profile = _obj(profiles[profile_id_input], "policy.profiles entry")
    if not profile.get("enabled", False):
        return _block("documentation_profile_disabled")
    if mode not in profile.get("allowed_modes", []):
        return _block("trigger_mode_not_allowed_by_profile")
    try:
        repository = _obj(change.get("repository"), "change.repository")
        provider = _nonempty(repository.get("provider"), "repository.provider")
        instance = _nonempty(repository.get("instance"), "repository.instance")
        namespace = _nonempty(repository.get("namespace"), "repository.namespace")
        name = _nonempty(repository.get("name"), "repository.name")
        repository_id = _nonempty(repository.get("id"), "repository.id")
        target_ref = _nonempty(change.get("target_ref"), "change.target_ref")
        target_sha = _nonempty(change.get("resulting_sha"), "change.resulting_sha")
        if not re.fullmatch(r"(?:[0-9a-f]{40}|[0-9a-f]{64})", target_sha):
            raise InputError("change.resulting_sha must be a full lowercase Git object ID")
        change_id = _nonempty(change.get("id"), "change.id")
        profile_id = _nonempty(profile.get("id"), "policy profile.id")
        profile_version = _nonempty(profile.get("version"), "policy profile.version")
        map_version = _nonempty(profile.get("dependency_map_version"), "policy profile.dependency_map_version")
    except InputError as exc:
        return _block("missing_identity_or_revision", {"error": str(exc)})
    allowed_repositories = policy.get("allowed_repositories")
    repository_identity = {"provider": provider, "instance": instance, "namespace": namespace, "name": name, "id": repository_id}
    if not isinstance(allowed_repositories, list) or repository_identity not in allowed_repositories:
        return _block("source_repository_not_allowlisted")
    if target_ref not in profile.get("allowed_refs", []):
        return _block("target_ref_not_allowlisted", {"target_ref": target_ref})
    if not profile.get("dependency_map_complete", False):
        return _block("documentation_dependency_map_incomplete")
    if mode == "committed_green":
        remote = _obj(verification.get("remote_ref"), "verification.remote_ref")
        if remote.get("verified") is not True or remote.get("repository_id") != repository_id or not remote.get("evidence_ref") or remote.get("ref") != target_ref or remote.get("sha") != target_sha:
            return _block("remote_commit_not_verified_on_target_ref")
    else:
        merged = _obj(verification.get("merge"), "verification.merge")
        if merged.get("verified") is not True or merged.get("repository_id") != repository_id or not merged.get("evidence_ref") or merged.get("resulting_sha") != target_sha:
            return _block("merge_or_resulting_revision_not_verified")
        if merged.get("target_ref") != target_ref:
            return _block("merged_target_ref_mismatch")
    report = _obj(verification.get("report"), "verification.report")
    expected_report_kind = "committed" if mode == "committed_green" else "merged"
    if report.get("verified") is not True or report.get("repository_id") != repository_id or report.get("target_ref") != target_ref or not report.get("evidence_ref") or report.get("kind") != expected_report_kind or report.get("resulting_sha") != target_sha:
        return _block("committed_or_merged_report_not_verified_for_revision")
    checks = _obj(verification.get("checks"), "verification.checks")
    if checks.get("revision_sha") != target_sha:
        return _block("required_checks_bound_to_different_revision")
    if checks.get("inventory_complete") is not True or checks.get("required_set_known") is not True:
        return _block("required_check_inventory_incomplete_or_unknown")
    items = checks.get("items")
    if not isinstance(items, list) or not items:
        return _block("required_check_inventory_empty_or_missing")
    if any(not isinstance(item, dict) or not isinstance(item.get("required"), bool) for item in items):
        return _block("check_requiredness_missing_or_ambiguous")
    required = [item for item in items if item.get("required") is True]
    if not required:
        return _block("no_verified_required_checks")
    bad = []
    for item in required:
        state = str(item.get("state", "unknown")).lower()
        if item.get("repository_id") != repository_id or not item.get("evidence_ref") or item.get("revision_sha") != target_sha or state not in SUCCESS_STATES:
            bad.append({"id": item.get("id", "unknown"), "state": state, "revision_sha": item.get("revision_sha")})
    if bad:
        return _block("one_or_more_required_checks_not_successful", {"checks": bad})
    changed_paths = change.get("changed_paths")
    if not isinstance(changed_paths, list) or not changed_paths or any(not isinstance(p, str) or not p or p.startswith("/") or ".." in Path(p).parts for p in changed_paths):
        return _block("changed_path_inventory_missing_or_unsafe")
    targets = profile.get("targets")
    if not isinstance(targets, list) or not targets:
        return _block("documentation_targets_missing")
    selected, excluded = [], []
    for target in targets:
        if not isinstance(target, dict):
            return _block("invalid_documentation_target_record")
        tid, patterns = target.get("id"), target.get("source_globs")
        if not isinstance(tid, str) or not isinstance(patterns, list) or not all(isinstance(p, str) for p in patterns):
            return _block("invalid_documentation_dependency_mapping")
        matched = any(fnmatch.fnmatchcase(path, pattern) for path in changed_paths for pattern in patterns)
        if not matched:
            continue
        if target.get("disposition") != "writable" or target.get("owner") != "canonical":
            excluded.append({"id": tid, "reason": "not_canonical_writable_target"})
            continue
        path = target.get("path")
        if not isinstance(path, str) or not path or path.startswith("/") or ".." in Path(path).parts:
            return _block("unsafe_documentation_target_path", {"target": tid})
        selected.append({"id": tid, "path": path, "owner": "canonical"})
    if not selected:
        return _block("no_explicitly_owned_documentation_targets_matched", {"excluded": excluded})
    key_material = {"change_id": change_id, "resulting_sha": target_sha, "profile_id": profile_id,
                    "profile_version": profile_version, "dependency_map_version": map_version}
    key = hashlib.sha256(json.dumps(key_material, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    return {"schema_version": SCHEMA_VERSION, "eligible": True, "decision": "plan_only",
            "dispatch": "not_dispatched", "trigger_mode": mode,
            "source": {"provider": provider, "instance": instance, "namespace": namespace,
                       "repository": name, "repository_id": repository_id, "change_id": change_id,
                       "target_ref": target_ref, "resulting_sha": target_sha},
            "checks": {"revision_sha": target_sha, "required_count": len(required),
                       "successful_required_count": len(required)},
            "docs_profile": {"id": profile_id, "version": profile_version, "dependency_map_version": map_version},
            "targets": sorted(selected, key=lambda x: x["id"]),
            "excluded_targets": sorted(excluded, key=lambda x: x["id"]),
            "idempotency_key": key,
            "next_step": "submit this plan to the existing authorized Workflow Dispatch and README Refresh owners after pre-dispatch revalidation"}

def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--evidence", type=Path, required=True)
    parser.add_argument("--policy", type=Path, default=Path("config/docs-trigger-policy.json"))
    args = parser.parse_args()
    try:
        evidence = json.loads(args.evidence.read_text(encoding="utf-8"))
        policy = json.loads(args.policy.read_text(encoding="utf-8"))
        result = evaluate(evidence, policy)
    except (OSError, json.JSONDecodeError, InputError) as exc:
        result = _block("invalid_input", {"error": str(exc)})
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0 if result.get("eligible") else 1

if __name__ == "__main__":
    raise SystemExit(main())
