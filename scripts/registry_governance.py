#!/usr/bin/env python3
"""Offline, deterministic registry governance primitives for ARME and ARIE.

This module consumes caller-supplied JSON only. It performs no network access,
credential resolution, provider writes, workflow dispatch, or state activation.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ID_RE = re.compile(r"^[a-z0-9]+(?:[.-][a-z0-9]+)*$")
SECRET_REF_RE = re.compile(r"^secret://[A-Za-z0-9._/-]+$")
SENSITIVE_KEY_RE = re.compile(r"(?:token|password|secret|private.?key|authorization|credential(?!_ref))", re.I)
REGISTRY_STATES = {
    "proposed", "registered", "validating", "available", "degraded",
    "suspended", "deprecated", "retired", "unknown",
}
TRANSITIONS = {
    "proposed": {"registered", "suspended"},
    "registered": {"validating", "suspended", "deprecated"},
    "validating": {"available", "degraded", "suspended"},
    "available": {"degraded", "suspended", "deprecated"},
    "degraded": {"validating", "available", "suspended", "deprecated"},
    "suspended": {"validating", "deprecated", "retired"},
    "deprecated": {"retired"},
    "retired": set(),
    "unknown": {"validating", "suspended"},
}


def canonical_json(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def digest(value: Any) -> str:
    return hashlib.sha256(canonical_json(value).encode("utf-8")).hexdigest()


def stable_finding_id(code: str, subject: str, evidence: Any = None) -> str:
    return f"finding-{digest([code, subject, evidence])[:16]}"


def _safe(value: Any) -> Any:
    """Return JSON-safe data with sensitive-key values removed recursively."""
    if isinstance(value, dict):
        return {
            str(key): ("[REDACTED]" if SENSITIVE_KEY_RE.search(str(key)) else _safe(item))
            for key, item in sorted(value.items(), key=lambda pair: str(pair[0]))
        }
    if isinstance(value, list):
        return [_safe(item) for item in value]
    if isinstance(value, (str, int, float, bool)) or value is None:
        return value
    return "[UNSUPPORTED_VALUE]"


def _finding(code: str, subject: str, severity: str, message: str, evidence: Any = None) -> dict[str, Any]:
    return {
        "id": stable_finding_id(code, subject, evidence),
        "code": code,
        "subject": subject,
        "severity": severity,
        "message": message,
        "evidence": _safe(evidence),
    }


def validate_declaration(item: Any, allowed_providers: set[str]) -> list[dict[str, Any]]:
    errors: list[dict[str, Any]] = []
    if not isinstance(item, dict):
        return [_finding("invalid_declaration", "unknown", "error", "Registry declaration must be an object.")]
    identity = item.get("id", "unknown")
    required = ("id", "owner", "provider", "authority", "schema_version", "revision", "lifecycle")
    for field in required:
        if field not in item or item[field] in (None, ""):
            errors.append(_finding("missing_field", str(identity), "error", f"Required field is missing: {field}.", field))
    if "id" in item and (not isinstance(item["id"], str) or not ID_RE.fullmatch(item["id"])):
        errors.append(_finding("invalid_id", str(identity), "error", "Registry ID must be a stable lowercase identifier."))
    if "provider" in item and (not isinstance(item["provider"], str) or item["provider"] not in allowed_providers):
        errors.append(_finding("unknown_provider", str(identity), "error", "Provider is not explicitly allowlisted.", item.get("provider")))
    if "lifecycle" in item and (not isinstance(item["lifecycle"], str) or item["lifecycle"] not in REGISTRY_STATES):
        errors.append(_finding("invalid_lifecycle", str(identity), "error", "Registry lifecycle state is unsupported.", item.get("lifecycle")))
    if "schema_version" in item and (not isinstance(item["schema_version"], str) or not item["schema_version"].strip()):
        errors.append(_finding("invalid_schema_version", str(identity), "error", "Schema version must be a non-empty string."))
    if "revision" in item and (not isinstance(item["revision"], str) or not item["revision"].strip()):
        errors.append(_finding("invalid_revision", str(identity), "error", "Revision must be a non-empty opaque string."))
    if "credential_ref" in item and item["credential_ref"] is not None:
        ref = item["credential_ref"]
        if not isinstance(ref, str) or not SECRET_REF_RE.fullmatch(ref):
            errors.append(_finding("invalid_credential_reference", str(identity), "error", "Only opaque secret:// references are accepted; credential values are forbidden."))
    forbidden = [key for key in item if SENSITIVE_KEY_RE.search(str(key)) and key != "credential_ref"]
    for key in forbidden:
        errors.append(_finding("sensitive_field", str(identity), "error", "Sensitive values must not appear in registry metadata.", key))
    return sorted(errors, key=lambda row: (row["code"], row["id"]))


def audit_instances(
    declarations: list[Any],
    observations: list[Any] | None = None,
    *,
    allowed_providers: set[str] | None = None,
) -> dict[str, Any]:
    """Validate declared instances and compare supplied read-only observations."""
    providers = allowed_providers or set()
    findings: list[dict[str, Any]] = []
    inventory: list[dict[str, Any]] = []
    seen: set[str] = set()
    declaration_rows = declarations if isinstance(declarations, list) else [declarations]
    observed = {row.get("registry_id"): row for row in (observations if isinstance(observations, list) else []) if isinstance(row, dict)}
    for item in declaration_rows:
        findings.extend(validate_declaration(item, providers))
        if not isinstance(item, dict):
            continue
        rid = str(item.get("id", "unknown"))
        if rid in seen:
            findings.append(_finding("duplicate_registry_id", rid, "error", "Registry instance identity is duplicated."))
        seen.add(rid)
        observation = observed.get(rid)
        if observation is None:
            findings.append(_finding("missing_observation", rid, "warning", "No read-only observation was supplied."))
        elif observation.get("revision") != item.get("revision"):
            findings.append(_finding("revision_drift", rid, "warning", "Observed revision differs from the declared revision.", {
                "declared_revision": item.get("revision"), "observed_revision": observation.get("revision")
            }))
        inventory.append({
            "id": rid,
            "owner": item.get("owner"),
            "provider": item.get("provider"),
            "authority": item.get("authority"),
            "schema_version": item.get("schema_version"),
            "revision": item.get("revision"),
            "lifecycle": item.get("lifecycle"),
            "credential_ref_present": bool(item.get("credential_ref")),
            "observation": _safe(observation) if observation else None,
        })
    findings.sort(key=lambda row: (row["code"], row["subject"], row["id"]))
    inventory.sort(key=lambda row: row["id"])
    return {
        "contract": "arme.registry-inventory-report.v1",
        "mode": "offline_read_only",
        "execution_enabled": False,
        "mutation_enabled": False,
        "inventory": inventory,
        "findings": findings,
        "summary": {"registries": len(inventory), "findings": len(findings)},
    }


def plan_transition(
    declaration: dict[str, Any],
    target_state: str,
    *,
    expected_revision: str,
    policy_version: str,
    evidence_refs: list[str],
) -> dict[str, Any]:
    """Create a deterministic transition proposal; never applies it."""
    if not isinstance(declaration, dict):
        declaration = {}
        errors = ["invalid_declaration"]
    else:
        errors = []
    rid = str(declaration.get("id", "unknown"))
    current = declaration.get("lifecycle")
    if declaration.get("revision") != expected_revision:
        errors.append("stale_revision")
    if not isinstance(current, str) or current not in REGISTRY_STATES or not isinstance(target_state, str) or target_state not in REGISTRY_STATES:
        errors.append("unknown_lifecycle_state")
    elif target_state not in TRANSITIONS.get(current, set()):
        errors.append("unsupported_transition")
    if not isinstance(policy_version, str) or not policy_version.strip():
        errors.append("missing_policy_version")
    if not isinstance(evidence_refs, list) or not evidence_refs or any(not isinstance(x, str) or not x.strip() for x in evidence_refs):
        errors.append("missing_or_invalid_evidence")
    proposal = {
        "contract": "arme.registry-lifecycle-plan.v1",
        "registry_id": rid,
        "expected_revision": expected_revision,
        "from_state": current,
        "to_state": target_state,
        "policy_version": policy_version,
        "evidence_refs": sorted({value for value in evidence_refs if isinstance(value, str) and value.strip()}) if isinstance(evidence_refs, list) else [],
        "preconditions": ["target revision must still match", "transition policy must be re-evaluated at execution"],
        "postconditions": ["independent read-back confirms target lifecycle state and new revision"],
        "execution_enabled": False,
        "mutation_enabled": False,
        "status": "blocked" if errors else "proposed",
        "errors": sorted(set(errors)),
    }
    proposal["plan_digest"] = digest(proposal)
    return proposal


def integrate_snapshots(
    snapshots: list[Any],
    mappings: dict[str, str],
    *,
    canonical_ids: set[str],
    evaluated_at: str,
    max_age_seconds: int,
    expected_schema_version: str,
) -> dict[str, Any]:
    """Normalize revision-pinned records using explicit source/record mappings."""
    findings: list[dict[str, Any]] = []
    normalized: list[dict[str, Any]] = []
    seen: dict[str, str] = {}
    snapshot_rows = snapshots if isinstance(snapshots, list) else [snapshots]
    if not isinstance(mappings, dict):
        findings.append(_finding("invalid_mapping_table", "integration", "error", "Explicit identity mappings must be an object."))
        mappings = {}
    known_canonical_ids = {value for value in canonical_ids if isinstance(value, str)} if isinstance(canonical_ids, (set, list, tuple)) else set()
    try:
        now = datetime.fromisoformat(evaluated_at.replace("Z", "+00:00"))
        if now.tzinfo is None:
            raise ValueError("timezone required")
        now = now.astimezone(timezone.utc)
    except (TypeError, ValueError):
        now = None
        findings.append(_finding("invalid_evaluation_time", "integration", "error", "Evaluation time must be timezone-aware ISO-8601."))
    if isinstance(max_age_seconds, bool) or not isinstance(max_age_seconds, int) or max_age_seconds < 0:
        findings.append(_finding("invalid_freshness_policy", "integration", "error", "Maximum age must be a non-negative integer."))
        max_age_seconds = 0
    for snapshot in snapshot_rows:
        if not isinstance(snapshot, dict):
            findings.append(_finding("invalid_snapshot", "unknown", "error", "Snapshot must be an object."))
            continue
        source = snapshot.get("source_id")
        revision = snapshot.get("source_revision")
        if not isinstance(source, str) or not ID_RE.fullmatch(source) or not isinstance(revision, str) or not revision:
            findings.append(_finding("invalid_snapshot_identity", str(source), "error", "Snapshot requires stable source_id and source_revision."))
            continue
        if snapshot.get("schema_version") != expected_schema_version:
            findings.append(_finding("unsupported_schema", source, "error", "Snapshot schema version is unsupported.", snapshot.get("schema_version")))
        if snapshot.get("complete") is not True:
            findings.append(_finding("incomplete_source_coverage", source, "warning", "Snapshot does not declare complete source coverage."))
        observed_at = snapshot.get("observed_at")
        try:
            observed = datetime.fromisoformat(str(observed_at).replace("Z", "+00:00"))
            if observed.tzinfo is None:
                raise ValueError("timezone required")
            age = (now - observed.astimezone(timezone.utc)).total_seconds() if now else None
            if age is not None and (age < 0 or age > max_age_seconds):
                findings.append(_finding("stale_snapshot", source, "warning", "Snapshot is outside the permitted freshness window.", {"age_seconds": age}))
        except (TypeError, ValueError):
            findings.append(_finding("invalid_observation_time", source, "error", "Snapshot observation time must be timezone-aware ISO-8601."))
        records = snapshot.get("records")
        if not isinstance(records, list):
            findings.append(_finding("invalid_records", source, "error", "Snapshot records must be an array."))
            continue
        for record in records:
            if not isinstance(record, dict) or not isinstance(record.get("record_id"), str):
                findings.append(_finding("invalid_record", source, "error", "Each record requires a string record_id."))
                continue
            external_id = record["record_id"]
            map_key = f"{source}:{external_id}"
            canonical_id = mappings.get(map_key)
            if canonical_id is None:
                findings.append(_finding("unmapped_identity", map_key, "warning", "No explicit source-record to canonical-ID mapping exists."))
                continue
            if not isinstance(canonical_id, str) or not ID_RE.fullmatch(canonical_id):
                findings.append(_finding("invalid_mapping_target", map_key, "error", "Mapping target must be a stable canonical ID.", canonical_id))
                continue
            if canonical_id not in known_canonical_ids:
                findings.append(_finding("unknown_canonical_identity", map_key, "error", "Mapping points to an undeclared canonical ID.", canonical_id))
                continue
            if record.get("schema_version") != expected_schema_version:
                findings.append(_finding("record_schema_mismatch", map_key, "error", "Record schema version is unsupported.", record.get("schema_version")))
            prior_source = seen.get(canonical_id)
            if prior_source is not None:
                findings.append(_finding("duplicate_canonical_identity", canonical_id, "error", "Multiple source records map to the same canonical identity.", [prior_source, map_key]))
                continue
            seen[canonical_id] = map_key
            normalized.append({
                "canonical_id": canonical_id,
                "source_id": source,
                "source_revision": revision,
                "source_record_id": external_id,
                "schema_version": record.get("schema_version"),
                "payload": _safe(record.get("payload", {})),
            })
    normalized.sort(key=lambda row: (row["canonical_id"], row["source_id"], row["source_record_id"]))
    findings.sort(key=lambda row: (row["code"], row["subject"], row["id"]))
    return {
        "contract": "arie.registry-integration-report.v1",
        "mode": "offline_read_only",
        "execution_enabled": False,
        "mutation_enabled": False,
        "normalized_records": normalized,
        "findings": findings,
        "source_revisions": sorted({
            (row.get("source_id"), row.get("source_revision"))
            for row in snapshot_rows if isinstance(row, dict) and isinstance(row.get("source_id"), str) and isinstance(row.get("source_revision"), str)
        }),
        "summary": {"snapshots": len(snapshot_rows), "records": len(normalized), "findings": len(findings)},
    }


def _load(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("audit", "integrate", "plan"))
    parser.add_argument("--input", required=True, type=Path)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--allowed-provider", action="append", default=[])
    parser.add_argument("--target-state")
    parser.add_argument("--expected-revision")
    parser.add_argument("--policy-version")
    parser.add_argument("--evidence-ref", action="append", default=[])
    parser.add_argument("--evaluated-at")
    parser.add_argument("--max-age-seconds", type=int, default=86400)
    parser.add_argument("--schema-version", default="1")
    args = parser.parse_args(argv)
    data = _load(args.input)
    if not isinstance(data, dict):
        parser.error("input JSON root must be an object")
    if args.mode == "audit":
        result = audit_instances(data.get("declarations", []), data.get("observations", []),
                                 allowed_providers=set(args.allowed_provider))
    elif args.mode == "integrate":
        raw_ids = data.get("canonical_ids", [])
        canonical_ids = {value for value in raw_ids if isinstance(value, str)} if isinstance(raw_ids, list) else set()
        result = integrate_snapshots(data.get("snapshots", []), data.get("mappings", {}),
                                     canonical_ids=canonical_ids,
                                     evaluated_at=args.evaluated_at or data.get("evaluated_at", ""),
                                     max_age_seconds=args.max_age_seconds,
                                     expected_schema_version=args.schema_version)
    else:
        result = plan_transition(data.get("declaration", {}), args.target_state or "",
                                 expected_revision=args.expected_revision or "",
                                 policy_version=args.policy_version or "",
                                 evidence_refs=args.evidence_ref)
    rendered = json.dumps(result, indent=2, sort_keys=True, ensure_ascii=False) + "\n"
    if args.output:
        args.output.write_text(rendered, encoding="utf-8")
    else:
        sys.stdout.write(rendered)
    return 1 if result.get("errors") or any(row.get("severity") == "error" for row in result.get("findings", [])) else 0


if __name__ == "__main__":
    raise SystemExit(main())
