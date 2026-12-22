#!/usr/bin/env python3
"""Offline, deterministic inventory planner for Agnostic Vault Engine.

This module handles non-secret metadata only. It never accesses a provider,
filesystem payload, network, shell, credential, key, or encrypted/decrypted data.
"""
from __future__ import annotations

import hashlib
import json
import re
from typing import Any

SCHEMA_VERSION = "1.0"
KINDS = {
    "encrypted_file", "secret_encryption", "kms", "audit",
    "knowledge", "snippet", "key_recovery", "credential_vault",
}
TRUST_STATES = {
    "unreviewed", "reference_only", "quarantined",
    "offline_qualified", "adapter_ready",
}
LICENSE_STATUSES = {"verified", "declared_unverified", "unknown", "not_applicable"}
REQUIRED_FIELDS = {
    "schema_version", "vault_id", "display_name", "kind", "provider",
    "repository_url", "default_branch", "source_sha", "license_status",
    "trust_state", "capabilities", "enabled",
}
ALLOWED_FIELDS = REQUIRED_FIELDS | {"notes"}
FORBIDDEN_KEYS = re.compile(
    r"(password|passwd|token|private.?key|secret.?value|credential|"
    r"recovery.?code|mfa|plaintext|decrypted.?payload|bearer|api.?key)",
    re.IGNORECASE,
)
VAULT_ID_RE = re.compile(r"^[a-z0-9][a-z0-9._-]{1,79}$")
SHA_RE = re.compile(r"^[0-9a-fA-F]{40,64}$")


class VaultManifestError(ValueError):
    """Raised when a vault descriptor is malformed or unsafe."""


def _reject_secret_fields(value: Any, path: str = "$") -> None:
    if isinstance(value, dict):
        for key, child in value.items():
            if FORBIDDEN_KEYS.search(str(key)):
                raise VaultManifestError(f"forbidden sensitive field at {path}.{key}")
            _reject_secret_fields(child, f"{path}.{key}")
    elif isinstance(value, list):
        for index, child in enumerate(value):
            _reject_secret_fields(child, f"{path}[{index}]")


def _require_string(item: dict[str, Any], field: str, *, maximum: int) -> str:
    value = item[field]
    if not isinstance(value, str) or not value.strip() or len(value) > maximum:
        raise VaultManifestError(f"{field} must be a non-empty string of at most {maximum} characters")
    return value


def validate_descriptor(item: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(item, dict):
        raise VaultManifestError("descriptor must be an object")
    _reject_secret_fields(item)
    missing = sorted(REQUIRED_FIELDS - item.keys())
    if missing:
        raise VaultManifestError("missing required fields: " + ", ".join(missing))
    unknown = sorted(item.keys() - ALLOWED_FIELDS)
    if unknown:
        raise VaultManifestError("unsupported fields: " + ", ".join(unknown))
    if item["schema_version"] != SCHEMA_VERSION:
        raise VaultManifestError("unsupported schema_version")
    vault_id = _require_string(item, "vault_id", maximum=80)
    if not VAULT_ID_RE.fullmatch(vault_id):
        raise VaultManifestError("invalid vault_id")
    _require_string(item, "display_name", maximum=120)
    _require_string(item, "provider", maximum=80)
    _require_string(item, "default_branch", maximum=120)
    kind = item["kind"]
    if not isinstance(kind, str) or kind not in KINDS:
        raise VaultManifestError("unsupported vault kind")
    trust_state = item["trust_state"]
    if not isinstance(trust_state, str) or trust_state not in TRUST_STATES:
        raise VaultManifestError("unsupported trust_state")
    license_status = item["license_status"]
    if not isinstance(license_status, str) or license_status not in LICENSE_STATUSES:
        raise VaultManifestError("unsupported license_status")
    capabilities = item["capabilities"]
    if (
        not isinstance(capabilities, list)
        or not all(isinstance(value, str) and value.strip() for value in capabilities)
        or len(capabilities) != len(set(capabilities))
    ):
        raise VaultManifestError("capabilities must be a list of unique non-empty strings")
    if not isinstance(item["enabled"], bool):
        raise VaultManifestError("enabled must be boolean")
    if item["enabled"]:
        raise VaultManifestError("provider activation is not supported by the offline planner")
    repository_url = item["repository_url"]
    if not isinstance(repository_url, str) or not re.fullmatch(
        r"https://github\.com/[^\s]+", repository_url
    ):
        raise VaultManifestError("repository_url must be a GitHub HTTPS URL")
    source_sha = item["source_sha"]
    if source_sha is not None and (
        not isinstance(source_sha, str) or not SHA_RE.fullmatch(source_sha)
    ):
        raise VaultManifestError("source_sha must be a 40-64 character hexadecimal Git object ID or null")
    if "notes" in item and (
        not isinstance(item["notes"], str) or len(item["notes"]) > 2000
    ):
        raise VaultManifestError("notes must be a string of at most 2000 characters")
    if trust_state in {"offline_qualified", "adapter_ready"}:
        if source_sha is None or license_status != "verified":
            raise VaultManifestError("qualified descriptors require a pinned source SHA and verified license")
    return item


def build_plan(descriptors: list[dict[str, Any]], *, inventory_complete: bool) -> dict[str, Any]:
    if not isinstance(descriptors, list):
        raise VaultManifestError("descriptors must be a list")
    if not isinstance(inventory_complete, bool):
        raise VaultManifestError("inventory_complete must be boolean")
    validated = [validate_descriptor(item) for item in descriptors]
    ids = [item["vault_id"] for item in validated]
    if len(ids) != len(set(ids)):
        raise VaultManifestError("duplicate vault_id")
    records = []
    for item in sorted(validated, key=lambda x: x["vault_id"]):
        records.append({
            "vault_id": item["vault_id"],
            "kind": item["kind"],
            "provider": item["provider"],
            "trust_state": item["trust_state"],
            "qualification": "blocked" if item["trust_state"] in {"unreviewed", "quarantined"} else "metadata_only",
            "enabled": False,
            "source_sha": item["source_sha"],
            "license_status": item["license_status"],
            "capabilities": sorted(item["capabilities"]),
        })
    payload = {
        "schema_version": SCHEMA_VERSION,
        "mode": "offline_read_only",
        "inventory_complete": inventory_complete,
        "status": "incomplete" if not inventory_complete else "review_required",
        "records": records,
        "side_effects": [],
    }
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    payload["plan_sha256"] = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
    return payload


def main() -> int:
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", help="JSON file containing an array of non-secret vault descriptors")
    parser.add_argument("--inventory-complete", action="store_true")
    args = parser.parse_args()
    with open(args.manifest, "r", encoding="utf-8") as handle:
        data = json.load(handle)
    try:
        result = build_plan(data, inventory_complete=args.inventory_complete)
    except (VaultManifestError, json.JSONDecodeError) as exc:
        parser.error(str(exc))
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
