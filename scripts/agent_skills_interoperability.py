"""Deterministic, offline Agent Skills interoperability projections.

This module never imports or executes skill instructions, scripts, tools, or workflows.
"""
from __future__ import annotations

from datetime import datetime, timezone
import hashlib
from pathlib import Path
import re
from typing import Any


SCHEMA_VERSION = "1.0"
DIGEST_PATTERN = re.compile(r"^(?:sha256:)?[a-fA-F0-9]{64}$")


class InteroperabilityError(ValueError):
    """Invalid interoperability input."""


def _timestamp(value: str) -> datetime:
    if not isinstance(value, str) or not value:
        raise InteroperabilityError("timestamp must be an ISO-8601 string")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise InteroperabilityError("timestamp must be ISO-8601") from exc
    if parsed.tzinfo is None:
        raise InteroperabilityError("timestamp must include a timezone")
    return parsed.astimezone(timezone.utc)


def package_digest(record: dict[str, Any]) -> str:
    """Hash sorted relative paths and bytes; reject missing/escaping files."""
    raw_path = record.get("path")
    files = record.get("files")
    if not isinstance(raw_path, str) or not isinstance(files, list) or not files:
        raise InteroperabilityError("a package path and non-empty file inventory are required")
    package_root = Path(raw_path)
    if package_root.is_symlink():
        raise InteroperabilityError("package root must not be a symlink")
    root = package_root.resolve(strict=True)
    if any(not isinstance(item, dict) for item in files):
        raise InteroperabilityError("file inventory entries must be objects")
    digest = hashlib.sha256()
    for item in sorted(files, key=lambda entry: entry.get("path", "")):
        relative = item.get("path")
        if not isinstance(relative, str) or not relative:
            raise InteroperabilityError("file inventory entries require relative paths")
        relative_path = Path(relative)
        if relative_path.is_absolute() or ".." in relative_path.parts:
            raise InteroperabilityError("package inventory path escapes package root")
        unresolved = root
        for part in relative_path.parts:
            unresolved = unresolved / part
            if unresolved.is_symlink():
                raise InteroperabilityError("package inventory must contain regular files only")
        candidate = unresolved.resolve(strict=True)
        try:
            candidate.relative_to(root)
        except ValueError as exc:
            raise InteroperabilityError("package inventory path escapes package root") from exc
        if not candidate.is_file():
            raise InteroperabilityError("package inventory must contain regular files only")
        payload = candidate.read_bytes()
        digest.update(relative.encode("utf-8"))
        digest.update(b"\0")
        digest.update(payload)
        digest.update(b"\0")
    return "sha256:" + digest.hexdigest()


def normalize_skill_record(
    record: dict[str, Any],
    *,
    source_id: str,
    observed_at: str,
    revision: str | None = None,
    source_type: str = "workspace",
) -> dict[str, Any]:
    """Convert one discovered record into a digest-pinned descriptor."""
    if not isinstance(record, dict) or not record.get("ok"):
        raise InteroperabilityError("only successfully validated skill records can be normalized")
    name = record.get("name")
    description = record.get("description")
    if not isinstance(name, str) or not name or not isinstance(description, str) or not description:
        raise InteroperabilityError("validated skill record must have a name and description")
    if not isinstance(source_id, str) or not source_id.strip():
        raise InteroperabilityError("source_id must be non-empty")
    observed = _timestamp(observed_at)
    metadata = record.get("metadata") if isinstance(record.get("metadata"), dict) else {}
    raw_capabilities = metadata.get("capabilities", [])
    if not isinstance(raw_capabilities, list):
        raise InteroperabilityError("metadata.capabilities must be a list")
    capabilities = []
    for capability in raw_capabilities:
        if not isinstance(capability, str) or not capability.strip():
            raise InteroperabilityError("declared capabilities must be non-empty strings")
        capabilities.append({
            "capability_id": capability,
            "relationship_state": "pending",
        })
    package_format = record.get("format", "other")
    if package_format not in {"agent-skills", "legacy-markdown"}:
        package_format = "other"
    return {
        "schema_version": SCHEMA_VERSION,
        "skill_id": name,
        "name": name,
        "description": description,
        "version": metadata.get("version", "0.0.0+unversioned"),
        "package": {
            "format": package_format,
            "digest": package_digest(record),
            "source_path": record["path"],
            "schema_version": "agent-skills-v1" if package_format == "agent-skills" else "legacy-markdown-v1",
        },
        "provenance": {
            "source_type": source_type,
            "source_id": source_id,
            **({"revision": revision} if revision else {}),
            "observed_at": observed.isoformat().replace("+00:00", "Z"),
            "evidence": [{
                "kind": "package-inventory",
                "id": source_id,
                **({"revision": revision} if revision else {}),
            }],
        },
        "compatibility": list(metadata.get("compatibility", []))
        if isinstance(metadata.get("compatibility", []), list) else [],
        "dependencies": [],
        "safety_class": "unknown",
        "capabilities": capabilities,
    }


def evaluate_compatibility(
    descriptor: dict[str, Any],
    profile: dict[str, Any],
    *,
    evaluated_at: str,
    max_profile_age_seconds: int = 86400,
) -> dict[str, Any]:
    """Compare explicit declarations only; absence is unknown, never a guess."""
    now = _timestamp(evaluated_at)
    reasons: list[str] = []
    unsupported: list[str] = []
    lossy: list[str] = []
    status = "compatible"
    if not isinstance(descriptor, dict) or not isinstance(profile, dict):
        raise InteroperabilityError("descriptor and profile must be objects")
    skill_id = descriptor.get("skill_id")
    agent_id = profile.get("agent_id")
    if not skill_id or not agent_id:
        raise InteroperabilityError("descriptor.skill_id and profile.agent_id are required")
    if descriptor.get("schema_version") != SCHEMA_VERSION:
        status = "unsupported"
        reasons.append("unsupported skill descriptor schema version")
    package = descriptor.get("package") or {}
    supported_formats = profile.get("supported_skill_formats")
    if not isinstance(supported_formats, list):
        status = "unknown"
        reasons.append("agent profile does not declare supported skill formats")
    elif package.get("format") not in supported_formats:
        status = "unsupported"
        unsupported.append("skill format: " + str(package.get("format")))
        reasons.append("agent does not declare support for this skill format")
    supported_versions = profile.get("supported_schema_versions")
    schema_version = package.get("schema_version")
    if supported_versions is None:
        if status == "compatible":
            status = "unknown"
        reasons.append("agent profile does not declare supported schema versions")
    elif schema_version and schema_version not in supported_versions:
        status = "unsupported"
        unsupported.append("schema version: " + schema_version)
        reasons.append("agent does not declare support for this package schema version")
    capabilities = descriptor.get("capabilities", [])
    declared = profile.get("supported_capabilities")
    if not isinstance(declared, list):
        if status == "compatible":
            status = "unknown"
        reasons.append("agent profile lacks an explicit supported-capabilities declaration")
    else:
        for item in capabilities:
            capability_id = item.get("capability_id") if isinstance(item, dict) else None
            relationship = item.get("relationship_state") if isinstance(item, dict) else None
            if not capability_id:
                status = "unknown"
                reasons.append("skill contains an invalid capability reference")
            elif relationship in {"proposed", "pending", "unknown"}:
                if status not in {"unsupported", "blocked"}:
                    status = "unknown"
                reasons.append("capability relationship is not canonically resolved: " + capability_id)
            elif relationship == "unsupported" or capability_id not in declared:
                unsupported.append(capability_id)
                status = "unsupported"
                reasons.append("agent does not declare support for capability: " + capability_id)
    lossiness = profile.get("lossiness", [])
    if isinstance(lossiness, list) and lossiness:
        lossy.extend(str(item) for item in lossiness)
        if status == "compatible":
            status = "compatible_with_warnings"
        reasons.append("agent profile declares potentially lossy transformations")
    observed_value = profile.get("observed_at")
    try:
        observed = _timestamp(observed_value)
        age = (now - observed).total_seconds()
        if age < 0:
            if status not in {"unsupported", "blocked"}:
                status = "unknown"
            reasons.append("agent profile observation is from the future")
        elif age > max_profile_age_seconds:
            if status not in {"unsupported", "blocked"}:
                status = "unknown"
            reasons.append("agent profile evidence is stale")
    except InteroperabilityError:
        if status not in {"unsupported", "blocked"}:
            status = "unknown"
        reasons.append("agent profile observation timestamp is missing or invalid")
    if not reasons:
        reasons.append("all declared format, schema, and capability requirements are supported")
    digest = package.get("digest")
    return {
        "schema_version": SCHEMA_VERSION,
        "skill_id": skill_id,
        **({"skill_digest": digest} if isinstance(digest, str) and DIGEST_PATTERN.fullmatch(digest) else {}),
        "agent_id": agent_id,
        "agent_profile_revision": profile.get("revision", profile.get("adapter", {}).get("version", "unknown")),
        "status": status,
        "evaluated_at": now.isoformat().replace("+00:00", "Z"),
        "reasons": reasons,
        "unsupported_features": sorted(set(unsupported)),
        "lossy_transformations": sorted(set(lossy)),
        "evidence": list(profile.get("evidence", [])) if isinstance(profile.get("evidence", []), list) else [],
    }


def build_plan(
    descriptor: dict[str, Any],
    *,
    plan_id: str,
    target: dict[str, str],
    capability_id: str,
    engine_id: str,
    workflow_binding_id: str,
    operation_id: str,
    inputs: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Build a non-dispatchable plan; unresolved bindings are rejected."""
    if not isinstance(descriptor, dict) or not isinstance(descriptor.get("package"), dict):
        raise InteroperabilityError("normalized skill descriptor is required")
    digest = descriptor["package"].get("digest")
    if not isinstance(digest, str) or not DIGEST_PATTERN.fullmatch(digest):
        raise InteroperabilityError("plan requires a valid pinned SHA-256 package digest")
    if not isinstance(target, dict) or not target.get("kind") or not target.get("id"):
        raise InteroperabilityError("plan target requires kind and id")
    refs = descriptor.get("capabilities", [])
    matching = [item for item in refs if isinstance(item, dict) and item.get("capability_id") == capability_id]
    if not matching or matching[0].get("relationship_state") != "resolved":
        raise InteroperabilityError("plan requires a canonically resolved capability reference")
    if not all(isinstance(value, str) and value.strip() for value in (plan_id, capability_id, engine_id, workflow_binding_id, operation_id)):
        raise InteroperabilityError("plan identifiers must be non-empty strings")
    return {
        "schema_version": SCHEMA_VERSION,
        "plan_id": plan_id,
        "mode": "plan_only",
        "skill_id": descriptor["skill_id"],
        "skill_digest": digest,
        "target": dict(target),
        "capability_id": capability_id,
        "engine_id": engine_id,
        "workflow_binding_id": workflow_binding_id,
        "inputs": inputs or {},
        "expected_outputs": [],
        "operation_id": operation_id,
        "safety_class": descriptor.get("safety_class", "unknown"),
        "budget_class": "unspecified",
        "authorization": {"required": True, "decision": "not_requested"},
        "dispatch": {"owner": "FSA-Workflow-Dispatch", "state": "not_dispatched"},
        "postconditions": [],
    }
