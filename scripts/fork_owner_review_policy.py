#!/usr/bin/env python3
"""Offline, fail-closed evaluator for fork/clone owner review exemptions.

This module never calls a provider, changes repository settings, approves a PR,
or grants merge/authorization permission. It evaluates an evidence document.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any


def evaluate(document: dict[str, Any]) -> dict[str, Any]:
    errors: list[str] = []
    repo = document.get("repository") or {}
    owner = document.get("owner_principal") or {}
    author = document.get("author") or {}
    gates = document.get("other_gates") or {}

    if document.get("schema_version") != "1.0":
        errors.append("unsupported_or_missing_schema_version")
    if repo.get("relationship") not in {"standalone", "fork", "clone"}:
        errors.append("invalid_repository_relationship")
    for field in ("platform", "host", "owner_login", "owner_id", "name", "repository_id"):
        if not repo.get(field):
            errors.append(f"missing_repository_{field}")
    for field in ("login", "provider_user_id", "role_basis", "verification"):
        if not owner.get(field):
            errors.append(f"missing_owner_{field}")
    if owner.get("principal_type") != "human":
        errors.append("owner_principal_must_be_human")
    if owner.get("verified_repository_owner") is not True:
        errors.append("repository_owner_not_verified")
    if owner.get("accepted_policy") is not True:
        errors.append("owner_policy_acceptance_missing")
    if not owner.get("accepted_at"):
        errors.append("owner_policy_acceptance_timestamp_missing")
    if str(owner.get("accepted_repository_id", "")) != str(repo.get("repository_id", "")):
        errors.append("owner_policy_acceptance_repository_binding_mismatch")
    if str(owner.get("accepted_owner_id", "")) != str(repo.get("owner_id", "")):
        errors.append("owner_policy_acceptance_owner_binding_mismatch")

    verification = owner.get("verification")
    if not isinstance(verification, dict):
        verification = {}
    for field in ("provider", "host", "repository_id", "owner_id", "verified_at", "provider_evidence_id"):
        if not verification.get(field):
            errors.append(f"owner_verification_missing_{field}")
    if verification.get("provider") != repo.get("platform"):
        errors.append("owner_verification_provider_mismatch")
    if verification.get("host") != repo.get("host"):
        errors.append("owner_verification_host_mismatch")
    if str(verification.get("repository_id", "")) != str(repo.get("repository_id", "")):
        errors.append("owner_verification_repository_binding_mismatch")
    if str(verification.get("owner_id", "")) != str(repo.get("owner_id", "")):
        errors.append("owner_verification_owner_binding_mismatch")
    if owner.get("role_basis") not in {
        "creator", "founder", "lead_maintainer", "lead_developer"
    }:
        errors.append("owner_role_basis_not_eligible")
    if not author.get("login") or not author.get("provider_user_id"):
        errors.append("author_identity_incomplete")

    # A personal repository's human owner must match the repository owner
    # using both immutable provider ID and login. For an organization-owned
    # repository, a separate owner-approved human delegation is required.
    owner_scope = owner.get("scope")
    if repo.get("owner_type") == "user":
        if owner_scope != "personal_account_owner":
            errors.append("personal_repository_owner_scope_mismatch")
        if owner.get("login") != repo.get("owner_login"):
            errors.append("owner_login_does_not_match_repository_owner")
        if str(owner.get("provider_user_id")) != str(repo.get("owner_id")):
            errors.append("owner_id_does_not_match_repository_owner")
    elif repo.get("owner_type") == "organization":
        if owner_scope != "delegated_human_maintainer":
            errors.append("organization_owner_requires_human_delegation")
        delegation = owner.get("delegation_evidence")
        if not isinstance(delegation, dict):
            delegation = {}
        for field in ("organization_id", "repository_id", "delegate_user_id",
                      "delegated_by_user_id", "provider_evidence_id", "verified_at"):
            if not delegation.get(field):
                errors.append(f"organization_delegation_missing_{field}")
        if str(delegation.get("organization_id", "")) != str(repo.get("owner_id", "")):
            errors.append("organization_delegation_organization_mismatch")
        if str(delegation.get("repository_id", "")) != str(repo.get("repository_id", "")):
            errors.append("organization_delegation_repository_mismatch")
        if str(delegation.get("delegate_user_id", "")) != str(owner.get("provider_user_id", "")):
            errors.append("organization_delegation_human_identity_mismatch")
        if delegation.get("active") is not True or delegation.get("revoked") is not False:
            errors.append("organization_delegation_not_active")
        if delegation.get("provider_verified") is not True or delegation.get("owner_approved") is not True:
            errors.append("organization_delegation_not_provider_verified_and_owner_approved")
    else:
        errors.append("unsupported_repository_owner_type")

    # Fork/clone provenance must be explicit. The upstream/source owner is
    # never treated as the new repository's owner.
    if repo.get("relationship") in {"fork", "clone"}:
        if not repo.get("source_repository_id") or not repo.get("source_repository"):
            errors.append("source_repository_provenance_missing")
        if repo.get("source_owner_id") and str(repo.get("source_owner_id")) == str(repo.get("owner_id")):
            # This is not always impossible, but is ambiguous for owner transfer
            # or same-account clone cases; require an explicit attestation.
            if repo.get("same_owner_source_attestation") is not True:
                errors.append("same_owner_source_relationship_unattested")

    if errors:
        return {
            "schema_version": "1.0",
            "status": "blocked_insufficient_or_invalid_owner_evidence",
            "independent_review_exempt": False,
            "review_required": True,
            "review_exemption_reason": None,
            "errors": sorted(set(errors)),
            "other_gates_clear": False,
            "merge_permitted": False,
            "authorization_granted": False,
            "provider_writes_performed": False,
        }

    same_identity = (
        author.get("login") == owner.get("login")
        and str(author.get("provider_user_id")) == str(owner.get("provider_user_id"))
    )
    other_gates_clear = all(
        gates.get(key) is True
        for key in ("ci_clear", "security_clear", "policy_clear", "authorization_clear")
    )
    return {
        "schema_version": "1.0",
        "status": (
            "owner_exempt_review_not_required"
            if same_identity and other_gates_clear
            else "owner_exempt_but_other_gates_blocked"
            if same_identity
            else "review_required"
        ),
        "independent_review_exempt": bool(same_identity),
        "review_required": not same_identity,
        "review_exemption_reason": (
            "verified_repository_owner_authored_contribution"
            if same_identity else None
        ),
        "errors": [],
        "other_gates_clear": other_gates_clear,
        "merge_permitted": False,
        "authorization_granted": False,
        "provider_writes_performed": False,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    try:
        document = json.loads(args.input.read_text(encoding="utf-8"))
        if not isinstance(document, dict):
            raise ValueError("top-level JSON value must be an object")
        result = evaluate(document)
    except (OSError, json.JSONDecodeError, ValueError) as exc:
        print(json.dumps({"status": "error", "error": str(exc)}, sort_keys=True))
        return 2
    rendered = json.dumps(result, indent=2, sort_keys=True) + "\n"
    if args.output:
        args.output.write_text(rendered, encoding="utf-8")
    else:
        sys.stdout.write(rendered)
    return 0 if not result["errors"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
