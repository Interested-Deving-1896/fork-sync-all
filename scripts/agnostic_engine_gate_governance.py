#!/usr/bin/env python3
"""Read-only, fail-closed validation of per-engine gate profiles and evidence.

This module describes and audits gate requirements. It is not an authorization
decision point, registry, dispatcher, credential broker, or provider writer.
"""
from __future__ import annotations
import argparse
import hashlib
import json
import re
import sys
from datetime import datetime
from pathlib import Path
from typing import Any

PROFILE_ID = re.compile(r"^[a-z0-9][a-z0-9.-]{1,62}$")
REVISION_ID = re.compile(r"^(?:[0-9a-f]{40}|[0-9a-f]{64})$")

def _valid_revision(value: Any) -> bool:
    return isinstance(value, str) and bool(REVISION_ID.fullmatch(value))

def _valid_timestamp(value: Any) -> bool:
    if not isinstance(value, str) or not value.strip():
        return False
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return False
    return parsed.tzinfo is not None

RISK_CLASSES = {"low", "moderate", "high", "critical"}
SAFETY_CLASSES = {"read_only", "plan_only", "controlled_write", "live_mutation"}
EXECUTION_BOUNDARIES = {"read_only", "plan_only", "authorized_writer_only"}
VERIFICATION_BOUNDARIES = {"independent_readback", "independent_audit", "not_applicable"}
EVIDENCE_STATES = {"verified", "missing", "stale", "unsupported", "contradictory", "unverified"}

class GateProfileError(ValueError):
    """Raised for malformed profile or evidence documents."""

def _nonempty(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())

def _string_list(value: Any, field: str, errors: list[str]) -> None:
    if not isinstance(value, list) or any(not _nonempty(item) for item in value):
        errors.append(f"{field} must be an array of non-empty strings")
    elif len(value) != len(set(value)):
        errors.append(f"{field} must not contain duplicates")

def validate_profile(profile: Any) -> list[str]:
    """Return deterministic validation errors; never infer missing requirements."""
    errors: list[str] = []
    if not isinstance(profile, dict):
        return ["profile must be a JSON object"]
    if type(profile.get("profile_schema_version")) is not int or profile.get("profile_schema_version") != 1:
        errors.append("profile_schema_version must be integer 1")
    for field in ("profile_id", "engine_id"):
        value = profile.get(field)
        if not _nonempty(value) or not PROFILE_ID.fullmatch(value):
            errors.append(f"{field} must be a lowercase stable identifier")
    owner = profile.get("owner")
    if not isinstance(owner, dict) or not _nonempty(owner.get("issue_ref")) or not re.fullmatch(r"#[1-9][0-9]*", owner.get("issue_ref", "")):
        errors.append("owner.issue_ref must identify the owning GitHub issue")
    if not isinstance(profile.get("risk_class"), str) or profile.get("risk_class") not in RISK_CLASSES:
        errors.append("risk_class is missing or unsupported")
    if not isinstance(profile.get("safety_class"), str) or profile.get("safety_class") not in SAFETY_CLASSES:
        errors.append("safety_class is missing or unsupported")
    if not isinstance(profile.get("execution_boundary"), str) or profile.get("execution_boundary") not in EXECUTION_BOUNDARIES:
        errors.append("execution_boundary is missing or unsupported")
    if not isinstance(profile.get("verification_boundary"), str) or profile.get("verification_boundary") not in VERIFICATION_BOUNDARIES:
        errors.append("verification_boundary is missing or unsupported")
    for field in ("capabilities", "mutation_classes", "required_approvals", "provider_capabilities", "credential_classes", "dependencies"):
        _string_list(profile.get(field), field, errors)
    if not isinstance(profile.get("recovery_behavior"), str) or not profile["recovery_behavior"].strip():
        errors.append("recovery_behavior must be documented")
    requirements = profile.get("required_evidence")
    if not isinstance(requirements, list):
        errors.append("required_evidence must be an array")
    else:
        seen: set[str] = set()
        for index, item in enumerate(requirements):
            prefix = f"required_evidence[{index}]"
            if not isinstance(item, dict):
                errors.append(f"{prefix} must be an object")
                continue
            requirement_id = item.get("id")
            if not _nonempty(requirement_id):
                errors.append(f"{prefix}.id is required")
            elif requirement_id in seen:
                errors.append(f"required_evidence contains duplicate id: {requirement_id}")
            else:
                seen.add(requirement_id)
            if not _nonempty(item.get("owner_issue")) or not re.fullmatch(r"#[1-9][0-9]*", item.get("owner_issue", "")):
                errors.append(f"{prefix}.owner_issue must be a GitHub issue reference")
            if not _nonempty(item.get("verification_method")):
                errors.append(f"{prefix}.verification_method is required")
            if type(item.get("required")) is not bool:
                errors.append(f"{prefix}.required must be boolean")
    bindings = profile.get("workflow_bindings")
    if not isinstance(bindings, list):
        errors.append("workflow_bindings must be an array")
    else:
        for index, binding in enumerate(bindings):
            prefix = f"workflow_bindings[{index}]"
            if not isinstance(binding, dict):
                errors.append(f"{prefix} must be an object")
                continue
            for field in ("provider", "workflow", "purpose"):
                if not _nonempty(binding.get(field)):
                    errors.append(f"{prefix}.{field} is required")
    mutation_classes = profile.get("mutation_classes")
    if isinstance(mutation_classes, list) and mutation_classes and isinstance(profile.get("safety_class"), str) and profile.get("safety_class") in {"read_only", "plan_only"}:
        if any(not isinstance(item, str) or item not in {"none", "plan"} for item in mutation_classes):
            errors.append("read_only/plan_only profiles cannot declare live mutation classes")
    if (isinstance(profile.get("execution_boundary"), str)
            and profile.get("execution_boundary") in {"read_only", "plan_only"}
            and isinstance(profile.get("safety_class"), str)
            and profile.get("safety_class") in {"controlled_write", "live_mutation"}):
        errors.append("execution_boundary conflicts with the declared safety_class")
    return sorted(set(errors))

def profile_fingerprint(profile: dict[str, Any]) -> str:
    """Hash the exact normalized profile document for evidence binding."""
    encoded = json.dumps(profile, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()

def evaluate_evidence(profile: Any, evidence_doc: Any) -> dict[str, Any]:
    """Evaluate evidence completeness/freshness only; never authorize or execute."""
    profile_errors = validate_profile(profile)
    blockers: list[dict[str, str]] = []
    if profile_errors:
        blockers.extend({"code": "invalid_profile", "detail": error} for error in profile_errors)
    if not isinstance(evidence_doc, dict):
        blockers.append({"code": "invalid_evidence_document", "detail": "evidence document must be a JSON object"})
        evidence_doc = {}
    if type(evidence_doc.get("schema_version")) is not int or evidence_doc.get("schema_version") != 1:
        blockers.append({"code": "unsupported_evidence_schema", "detail": "schema_version must be integer 1"})
    if isinstance(profile, dict):
        if evidence_doc.get("profile_id") != profile.get("profile_id"):
            blockers.append({"code": "profile_mismatch", "detail": "evidence profile_id does not match the supplied profile"})
        if evidence_doc.get("profile_sha256") != profile_fingerprint(profile):
            blockers.append({"code": "profile_fingerprint_mismatch", "detail": "evidence is not bound to this exact profile content"})
        if evidence_doc.get("engine_id") != profile.get("engine_id"):
            blockers.append({"code": "engine_mismatch", "detail": "evidence engine_id does not match the supplied profile"})
    source_revision, observed_at = evidence_doc.get("source_revision"), evidence_doc.get("observed_at")
    if not _valid_revision(source_revision):
        blockers.append({"code": "invalid_source_revision", "detail": "evidence requires an immutable 40- or 64-character hexadecimal commit ID"})
    if not _valid_timestamp(observed_at):
        blockers.append({"code": "invalid_observed_at", "detail": "evidence requires a timezone-aware ISO-8601 observed_at timestamp"})
    required = profile.get("required_evidence", []) if isinstance(profile, dict) and isinstance(profile.get("required_evidence"), list) else []
    required_by_id = {item.get("id"): item for item in required if isinstance(item, dict) and _nonempty(item.get("id"))}
    raw_items = evidence_doc.get("evidence")
    if not isinstance(raw_items, list):
        blockers.append({"code": "invalid_evidence_list", "detail": "evidence must be an array"})
        raw_items = []
    observed: dict[str, list[dict[str, Any]]] = {}
    for index, item in enumerate(raw_items):
        if not isinstance(item, dict) or not _nonempty(item.get("requirement_id")):
            blockers.append({"code": "malformed_evidence", "detail": f"evidence[{index}] requires requirement_id"})
            continue
        observed.setdefault(item["requirement_id"], []).append(item)
    for requirement_id, items in sorted(observed.items()):
        if requirement_id not in required_by_id:
            blockers.append({"code": "unsupported_requirement", "detail": f"evidence references unregistered requirement {requirement_id}"})
        if len(items) > 1:
            blockers.append({"code": "contradictory_evidence", "detail": f"multiple evidence records exist for {requirement_id}"})
    results: list[dict[str, str]] = []
    for requirement_id, requirement in sorted(required_by_id.items()):
        if requirement.get("required") is False:
            continue
        items = observed.get(requirement_id, [])
        if not items:
            results.append({"requirement_id": requirement_id, "status": "missing"})
            blockers.append({"code": "missing_required_evidence", "detail": f"required evidence {requirement_id} is absent"})
            continue
        item = items[0]
        status = item.get("status")
        if not isinstance(status, str) or status not in EVIDENCE_STATES:
            status = "unsupported"
        if item.get("source_revision") != source_revision or not _valid_timestamp(item.get("observed_at")):
            status = "stale"
        results.append({"requirement_id": requirement_id, "status": status})
        if status != "verified":
            blockers.append({"code": f"{status}_required_evidence", "detail": f"required evidence {requirement_id} is {status}"})
    blockers = sorted(blockers, key=lambda item: (item["code"], item["detail"]))
    return {
        "schema_version": 1,
        "engine_id": profile.get("engine_id") if isinstance(profile, dict) else None,
        "profile_id": profile.get("profile_id") if isinstance(profile, dict) else None,
        "profile_sha256": profile_fingerprint(profile) if isinstance(profile, dict) else None,
        "profile_valid": not profile_errors,
        "gate_profile_status": "satisfied" if not blockers else "blocked",
        "evidence": results,
        "blockers": blockers,
        "authorization_decision": "not_evaluated",
        "execution": "none",
        "read_only": True,
    }

def _load_json(path: str) -> Any:
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise GateProfileError(f"cannot read JSON document {path}: {exc}") from exc

def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profile", required=True, help="path to one engine gate-profile JSON document")
    parser.add_argument("--evidence", help="path to a revision-pinned evidence JSON document")
    args = parser.parse_args(argv)
    try:
        profile = _load_json(args.profile)
        if args.evidence:
            report = evaluate_evidence(profile, _load_json(args.evidence))
            print(json.dumps(report, indent=2, sort_keys=True))
            return 0 if report["gate_profile_status"] == "satisfied" else 2
        errors = validate_profile(profile)
        print(json.dumps({"profile_valid": not errors, "errors": errors, "authorization_decision": "not_evaluated", "execution": "none", "read_only": True}, indent=2, sort_keys=True))
        return 0 if not errors else 2
    except GateProfileError as exc:
        print(str(exc), file=sys.stderr)
        return 2

if __name__ == "__main__":
    raise SystemExit(main())
