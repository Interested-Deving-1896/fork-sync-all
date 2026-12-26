#!/usr/bin/env python3
"""Read-only bridge reporting candidate GitHub App installation evidence to FSA onboarding/vouch workflows.

This reports evidence state only. It never authenticates to GitHub, mints tokens,
changes installations, assigns human trust, or authorizes an FSA operation.
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any


def load_json(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError("expected_object")
    return value


def evaluate(target_repository: str, principal: str | None, root: Path) -> dict[str, Any]:
    bridge = load_json(root / "config/github-app-onboarding-vouch-bridge.json")
    profile = load_json(root / bridge["profile"])
    attestation_path = root / bridge["attestation"]
    evidence_state = "missing"
    matched = False
    attestation_result: dict[str, Any] | None = None

    if attestation_path.is_file():
        command = [
            sys.executable,
            str(root / bridge["validator"]),
            str(attestation_path),
            "--profile",
            str(root / bridge["profile"]),
        ]
        completed = subprocess.run(command, capture_output=True, text=True, check=False)
        if completed.returncode == 0:
            try:
                attestation_result = json.loads(completed.stdout)
                evidence_state = "candidate_structurally_valid_unverified"
                # The validator result deliberately does not establish authenticity.
                # Read the target relationship only after structural validation.
                envelope = load_json(attestation_path)
                relationships = envelope["signed_payload"]["installation"]["repository_relationships"]
                matched = any(
                    item.get("canonical_source", "").lower() == target_repository.lower()
                    for item in relationships
                    if isinstance(item, dict)
                )
                if not matched:
                    evidence_state = "target_not_in_candidate_attestation"
            except (json.JSONDecodeError, KeyError, TypeError):
                evidence_state = "invalid"
        else:
            evidence_state = "invalid"

    result = {
        "schema_version": "1.0",
        "bridge_id": bridge["bridge_id"],
        "target_repository": target_repository,
        "principal": principal,
        "app_profile_id": profile.get("profile_id"),
        "app_id": profile.get("app_identity", {}).get("app_id"),
        "profile_status": profile.get("status", "unknown"),
        "installation_evidence_state": evidence_state,
        "target_repository_binding_present": matched,
        "attestation_signature_status": (
            attestation_result.get("signature_status", "not_checked")
            if attestation_result else "not_checked"
        ),
        "installation_verification": "not_verified",
        "human_vouch_status": "not_evaluated",
        "human_trust_tier": "unchanged",
        "authorization_authority": "FSA Global Authorization Gate #1011",
        "authorization_granted": False,
        "token_minting_enabled": False,
        "execution_enabled": False,
        "limitations": [
            "A structurally valid candidate attestation is not cryptographic signature verification.",
            "No live GitHub App or installation metadata was queried.",
            "App installation evidence never establishes human identity, vouch, or trust tier.",
            "This bridge cannot authorize dispatches, writes, token issuance, or installation changes."
        ]
    }
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repository", required=True, help="Exact owner/repository target")
    parser.add_argument("--principal", help="Optional human or agent login; never treated as vouched")
    parser.add_argument("--root", type=Path, default=Path("."))
    args = parser.parse_args()
    if args.repository.count("/") != 1 or any(not part for part in args.repository.split("/")):
        parser.error("--repository must be owner/repository")
    try:
        result = evaluate(args.repository, args.principal, args.root)
    except (OSError, ValueError, KeyError, json.JSONDecodeError) as exc:
        print(json.dumps({"error": type(exc).__name__, "execution_enabled": False}), file=sys.stderr)
        return 2
    rendered = json.dumps(result, indent=2, sort_keys=True)
    print(rendered)
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        with open(summary, "a", encoding="utf-8") as stream:
            stream.write("### GitHub App installation evidence (read-only)\n\n")
            stream.write(f"- Target: `{args.repository}`\n")
            stream.write(f"- Evidence: `{result['installation_evidence_state']}`\n")
            stream.write("- Installation verification: **not verified**\n")
            stream.write("- Human vouch: **evaluated separately; unchanged**\n")
            stream.write("- FSA authorization: **not granted by this bridge**\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
