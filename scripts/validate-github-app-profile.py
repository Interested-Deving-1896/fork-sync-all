#!/usr/bin/env python3
"""Validate the reusable FSA GitHub App profile and its fail-closed invariants.

This is an offline policy-document validator. It does not contact GitHub,
inspect credentials, verify signatures, install Apps, or authorize mutations.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

PROFILE_ID = re.compile(r"^fsa\\.github-app\\.[a-z0-9][a-z0-9-]{1,63}$")
ALLOWED_CLASSES = {"fsa_managed", "fsa_mirrored", "fsa_imported", "fsa_template_consumer", "uaapi_downstream"}
REQUIRED_FSA_CLASSES = {"fsa_managed", "fsa_mirrored", "fsa_imported", "fsa_template_consumer"}
REQUIRED_VENDOR_BINDING = {
    "vendor_id": "fsa.vendor.fork-sync-all",
    "vendor_version": "1.0.0",
    "authority": "Interested-Deving-1896/fork-sync-all",
    "contract_issue": 1205,
    "layout_contract": "fsa.repository",
}
REQUIRED_READ_PERMISSIONS = {"metadata": "read", "contents": "read", "actions": "read", "checks": "read", "pull_requests": "read"}
REQUIRED_VERIFICATION = {
    "require_github_metadata_readback", "require_owner_identity_check",
    "require_permission_diff_review", "require_webhook_endpoint_challenge",
    "require_private_key_presence_check", "require_signed_installation_attestation",
}


class ProfileError(ValueError):
    pass


def validate(profile: dict[str, Any]) -> dict[str, Any]:
    if profile.get("schema_version") != "1.0" or profile.get("status") != "candidate":
        raise ProfileError("profile must use schema 1.0 and remain candidate until independently verified")
    if not isinstance(profile.get("profile_id"), str) or not PROFILE_ID.fullmatch(profile["profile_id"]):
        raise ProfileError("invalid profile_id")
    if not isinstance(profile.get("profile_version"), int) or isinstance(profile.get("profile_version"), bool) or profile["profile_version"] < 1:
        raise ProfileError("profile_version must be a positive integer")
    identity = profile.get("app_identity")
    if not isinstance(identity, dict) or not isinstance(identity.get("app_id"), int) or isinstance(identity.get("app_id"), bool) or identity["app_id"] <= 0:
        raise ProfileError("app_identity.app_id must be a positive integer")
    if not all(isinstance(identity.get(k), str) and identity[k].strip() for k in ("slug", "display_name")):
        raise ProfileError("App slug and display name are required")
    owner = profile.get("ownership")
    if not isinstance(owner, dict) or not isinstance(owner.get("owner_account"), str) or not owner["owner_account"].strip() or owner.get("owner_type") not in {"user", "organization"}:
        raise ProfileError("ownership must identify a user or organization owner")
    vendor = profile.get("vendor_binding")
    if not isinstance(vendor, dict) or vendor != REQUIRED_VENDOR_BINDING:
        raise ProfileError("vendor_binding must match the canonical FSA vendor identity and layout contract")
    install = profile.get("installation_policy")
    if not isinstance(install, dict) or install.get("repository_selection") != "selected" or install.get("deny_unregistered_repositories") is not True or install.get("require_per_installation_attestation") is not True:
        raise ProfileError("installations must be selected, deny unregistered repositories, and require per-installation attestation")
    classes = install.get("allowed_repository_classes")
    if not isinstance(classes, list) or any(not isinstance(item, str) for item in classes) or len(classes) != len(set(classes)) or set(classes) != REQUIRED_FSA_CLASSES | {"uaapi_downstream"}:
        raise ProfileError("profile must include all four FSA repository classes and the explicit UAAPI downstream class, with no unknown classes")
    permissions = profile.get("permissions")
    if not isinstance(permissions, dict) or not permissions:
        raise ProfileError("permissions must be a non-empty object")
    for name, level in permissions.items():
        if not isinstance(name, str) or not re.fullmatch(r"[a-z][a-z0-9_]{0,63}", name) or level not in {"none", "read", "write"}:
            raise ProfileError("invalid permission name or level")
    if any(level == "write" for level in permissions.values()):
        raise ProfileError("candidate baseline profile must not grant write permissions")
    for name, level in REQUIRED_READ_PERMISSIONS.items():
        if permissions.get(name) != level:
            raise ProfileError(f"baseline permission {name} must remain {level}")
    if profile.get("events") != []:
        raise ProfileError("candidate profile must not subscribe to webhook events")
    features = profile.get("features")
    if not isinstance(features, dict) or any(features.get(k) is not False for k in ("oauth", "device_flow", "webhook")):
        raise ProfileError("OAuth, Device Flow, and webhooks must remain disabled in the candidate baseline")
    verification = profile.get("verification_policy")
    if not isinstance(verification, dict) or set(verification) != REQUIRED_VERIFICATION or any(v is not True for v in verification.values()):
        raise ProfileError("all independent verification gates must be required")
    actions = profile.get("human_actions")
    if not isinstance(actions, list) or not actions:
        raise ProfileError("manual actions must be explicitly enumerated")
    ids = [a.get("id") for a in actions if isinstance(a, dict)]
    if len(ids) != len(actions) or len(ids) != len(set(ids)):
        raise ProfileError("human action records must be objects with unique IDs")
    for action in actions:
        if not all(isinstance(action.get(k), str) and action[k].strip() for k in ("id", "reason", "owner_role", "completion_evidence")):
            raise ProfileError("each human action must include reason, owner role, and completion evidence")
    return {
        "schema_version": "1.0",
        "valid": True,
        "profile_id": profile["profile_id"],
        "profile_version": profile["profile_version"],
        "status": "candidate",
        "vendor_id": vendor["vendor_id"],
        "repository_classes": classes,
        "verification_status": "not_verified",
        "installation_authorization": "not_granted",
        "human_action_count": len(actions),
        "execution_enabled": False,
        "limitations": [
            "Offline structural validation is not GitHub App verification.",
            "The profile is a desired baseline, not proof of an installation or credential.",
            "Each installation requires independent owner approval and signed attestation.",
            "FSA vendor identity and repository classification do not grant installation, repository access, permissions, or mutation authority.",
            "Imported repositories retain upstream ownership and provenance; FSA identity records the management relationship only.",
            "Mirrors retain source-to-destination direction and protected-target policy.",
            "Template consumers retain consumer-owned files and require explicit propagation policy.",
            "UAAPI downstream membership does not grant organization access; each organization must install/authorize the App and select exact repositories.",
            "No GitHub API, secret manager, identity provider, key service, or webhook endpoint was contacted."
        ]
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("profile", type=Path)
    args = parser.parse_args()
    try:
        value = json.loads(args.profile.read_text(encoding="utf-8"))
        if not isinstance(value, dict):
            raise ProfileError("profile document must be an object")
        result = validate(value)
    except (OSError, json.JSONDecodeError, ProfileError) as exc:
        print(f"error: {type(exc).__name__}", file=sys.stderr)
        return 2
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
