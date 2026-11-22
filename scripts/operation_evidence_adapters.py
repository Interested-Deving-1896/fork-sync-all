"""Read-only adapters for externally collected lifecycle evidence snapshots.

These adapters normalize supplied snapshots; they do not fetch from providers,
authenticate provider identities, or upgrade caller claims into observations.
A trusted collector/attestation integration is required for observed evidence.
"""
from __future__ import annotations

from datetime import datetime
from typing import Any, Mapping
import hashlib
import json

try:
    from . import operation_lifecycle
except ImportError:  # direct script/test loading
    import operation_lifecycle


SNAPSHOT_SCHEMA_VERSION = "1.0"
ADAPTERS = {
    "origins": {"source": "origins", "kinds": {"provenance", "license", "origin_revision", "dependency"}},
    "github": {"source": "github", "kinds": {"source_revision", "pull_request", "review", "branch_protection", "check_run"}},
    "gitlab": {"source": "gitlab", "kinds": {"source_revision", "merge_request", "approval", "pipeline", "protected_branch"}},
    "ci": {"source": "ci", "kinds": {"workflow_run", "job", "test_result", "build_result"}},
    "artifacts": {"source": "artifacts", "kinds": {"artifact_digest", "attestation", "signature_metadata", "sbom"}},
    "runners": {"source": "runners", "kinds": {"runner_identity", "runner_capability", "resource_observation", "quota_observation"}},
    "android": {"source": "android", "kinds": {"android_base", "device_tree", "kernel", "vendor_compatibility", "ota_metadata"}},
    "samsung": {"source": "samsung", "kinds": {"device_model", "device_variant", "csc", "one_ui_base", "firmware_provenance", "servicing_metadata"}},
}
CLAIM_STATES = {"declared", "inferred", "contradicted", "incomplete", "inaccessible", "unknown", "stale"}


class AdapterError(ValueError):
    """A supplied evidence snapshot violates the adapter contract."""


def _canonical_digest(value: Mapping[str, Any]) -> str:
    stable = {key: item for key, item in value.items() if key != "snapshot_digest"}
    try:
        encoded = json.dumps(stable, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    except (TypeError, ValueError) as exc:
        raise AdapterError("snapshot must contain JSON-compatible values") from exc
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


def adapt_snapshot(
    adapter_id: str, snapshot: Mapping[str, Any], expected_revision: str
) -> list[dict[str, Any]]:
    """Normalize an immutable provider snapshot into conservative evidence records.

    Snapshot integrity is checked, but a matching digest is not proof of origin.
    Consequently, source claims marked observed/human_approved are downgraded to
    declared. Contradictions and incomplete/unavailable states remain conservative.
    """
    if adapter_id not in ADAPTERS:
        raise AdapterError(f"unsupported adapter: {adapter_id}")
    if not isinstance(snapshot, Mapping):
        raise AdapterError("snapshot must be an object")
    if not isinstance(expected_revision, str) or not expected_revision.strip():
        raise AdapterError("expected_revision must be a non-empty string")
    if snapshot.get("schema_version") != SNAPSHOT_SCHEMA_VERSION:
        raise AdapterError("unsupported snapshot schema_version")
    if snapshot.get("adapter_id") != adapter_id:
        raise AdapterError("snapshot adapter_id does not match selected adapter")
    source_revision = snapshot.get("source_revision")
    if not isinstance(source_revision, str) or not source_revision.strip():
        raise AdapterError("source_revision must be a non-empty string")
    digest = snapshot.get("snapshot_digest")
    if not isinstance(digest, str) or digest != _canonical_digest(snapshot):
        raise AdapterError("snapshot_digest mismatch")
    captured_at = snapshot.get("captured_at")
    if not isinstance(captured_at, str) or not captured_at.strip():
        raise AdapterError("captured_at must be a non-empty ISO-8601 string")
    try:
        datetime.fromisoformat(captured_at.replace("Z", "+00:00"))
    except ValueError as exc:
        raise AdapterError("captured_at must be ISO-8601") from exc
    items = snapshot.get("evidence")
    if not isinstance(items, list):
        raise AdapterError("evidence must be an array")

    policy = ADAPTERS[adapter_id]
    normalized = []
    seen = set()
    for index, item in enumerate(items):
        if not isinstance(item, Mapping):
            raise AdapterError(f"evidence[{index}] must be an object")
        evidence_id = item.get("evidence_id")
        kind = item.get("kind")
        locator = item.get("locator")
        if not all(isinstance(value, str) and value.strip() for value in (evidence_id, kind, locator)):
            raise AdapterError(f"evidence[{index}] requires evidence_id, kind and locator")
        if evidence_id in seen:
            raise AdapterError(f"duplicate evidence_id: {evidence_id}")
        seen.add(evidence_id)
        if kind not in policy["kinds"]:
            raise AdapterError(f"unsupported {adapter_id} evidence kind: {kind}")
        claimed = item.get("status", "declared")
        if not isinstance(claimed, str) or claimed not in CLAIM_STATES | {"observed", "human_approved"}:
            raise AdapterError(f"unsupported evidence status: {claimed}")
        status = claimed if claimed in CLAIM_STATES else "declared"
        revision = item.get("revision", source_revision)
        if not isinstance(revision, str) or not revision.strip():
            raise AdapterError(f"evidence[{index}].revision must be a non-empty string")
        if revision != expected_revision and status != "contradicted":
            status = "stale"
        evidence_digest = item.get("digest", digest)
        summary = item.get(
            "summary", "Untrusted snapshot claim; independent verification required"
        )
        if not isinstance(evidence_digest, str) or not evidence_digest.strip():
            raise AdapterError(f"evidence[{index}].digest must be a non-empty string")
        if not isinstance(summary, str):
            raise AdapterError(f"evidence[{index}].summary must be a string")
        record = {
            "evidence_id": evidence_id,
            "kind": kind,
            "status": status,
            "source": policy["source"],
            "revision": revision,
            "locator": locator,
            "digest": evidence_digest,
            "summary": summary,
        }
        normalized.append(record)
    return operation_lifecycle.validate_evidence(normalized)


def adapt_origins(snapshot: Mapping[str, Any], expected_revision: str) -> list[dict[str, Any]]:
    return adapt_snapshot("origins", snapshot, expected_revision)


def adapt_github(snapshot: Mapping[str, Any], expected_revision: str) -> list[dict[str, Any]]:
    return adapt_snapshot("github", snapshot, expected_revision)


def adapt_gitlab(snapshot: Mapping[str, Any], expected_revision: str) -> list[dict[str, Any]]:
    return adapt_snapshot("gitlab", snapshot, expected_revision)


def adapt_ci(snapshot: Mapping[str, Any], expected_revision: str) -> list[dict[str, Any]]:
    return adapt_snapshot("ci", snapshot, expected_revision)


def adapt_artifacts(snapshot: Mapping[str, Any], expected_revision: str) -> list[dict[str, Any]]:
    return adapt_snapshot("artifacts", snapshot, expected_revision)


def adapt_runners(snapshot: Mapping[str, Any], expected_revision: str) -> list[dict[str, Any]]:
    return adapt_snapshot("runners", snapshot, expected_revision)


def adapt_android(snapshot: Mapping[str, Any], expected_revision: str) -> list[dict[str, Any]]:
    return adapt_snapshot("android", snapshot, expected_revision)


def adapt_samsung(snapshot: Mapping[str, Any], expected_revision: str) -> list[dict[str, Any]]:
    return adapt_snapshot("samsung", snapshot, expected_revision)
