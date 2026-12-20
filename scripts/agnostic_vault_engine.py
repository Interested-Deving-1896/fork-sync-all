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
FORBIDDEN_KEYS = re.compile(
    r"(password|passwd|token|private.?key|secret.?value|credential|"
    r"recovery.?code|mfa|plaintext|decrypted.?payload|bearer|api.?key)",
    re.IGNORECASE,
)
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


def validate_descriptor(item: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(item, dict):
        raise VaultManifestError("descriptor must be an object")
    _reject_secret_fields(item)
    required = {
        "schema_version", "vault_id", "display_name", "kind", "provider",
        "repository_url", "default_branch", "source_sha", "license_status",
        "trust_state", "capabilities", "enabled",
    }
    missing = sorted(required - item.keys())
    if missing:
        raise VaultManifestError("missing required fields: " + ", ".join(missing))
    if item["schema_version"] != SCHEMA_VERSION:
        raise VaultManifestError("unsupported schema_version")
    if not re.fullmatch(r"[a-z0-9][a-z0-9._-]{1,79}", str(item["vault_id"])):
        raise VaultManifestError("invalid vault_id")
    if item["kind"] not in KINDS:
        raise VaultManifestError("unsupported vault kind")
    if item["trust_state"] not in TRUST_STATES:
        raise VaultManifestError("unsupported trust_state")
    if item["license_status"] not in {"verified", "declared_unverified", "unknown", "not_applicable"}:
        raise VaultManifestError("unsupported license_status")
    if not isinstance(item["capabilities"], list) or not all(isinstance(x, str) for x in item["capabilities"]):
        raise VaultManifestError("capabilities must be a list of strings")
    if not isinstance(item["enabled"], bool):
        raise VaultManifestError("enabled must be boolean")
    if item["enabled"]:
        raise VaultManifestError("provider activation is not supported by the offline planner")
    if not isinstance(item["repository_url"], str) or not item["repository_url"].startswith("https://github.com/"):
        raise VaultManifestError("repository_url must be a GitHub HTTPS URL")
    if item["source_sha"] is not None and not SHA_RE.fullmatch(str(item["source_sha"])):
        raise VaultManifestError("source_sha must be a 40-64 character hexadecimal Git object ID or null")
    if item["trust_state"] in {"offline_qualified", "adapter_ready"}:
        if item["source_sha"] is None or item["license_status"] != "verified":
            raise VaultManifestError("qualified descriptors require a pinned source SHA and verified license")
    return item


def build_plan(descriptors: list[dict[str, Any]], *, inventory_complete: bool) -> dict[str, Any]:
    if not isinstance(descriptors, list):
        raise VaultManifestError("descriptors must be a list")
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
            "capabilities": sorted(set(item["capabilities"])),
        })
    payload = {
        "schema_version": SCHEMA_VERSION,
        "mode": "offline_read_only",
        "inventory_complete": bool(inventory_complete),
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
