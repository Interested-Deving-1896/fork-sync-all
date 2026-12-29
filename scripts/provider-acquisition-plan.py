#!/usr/bin/env python3
"""Build a non-executable, offline provider archive acquisition plan.

This tool validates metadata and requires explicit repository + immutable
commit allowlisting. It does not make network requests, download bytes,
access credentials, extract archives, execute source, or write repositories.
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import sys
from pathlib import Path

_VALIDATOR = Path(__file__).with_name("provider-evidence.py")
_spec = importlib.util.spec_from_file_location("fsa_provider_evidence", _VALIDATOR)
_validator = importlib.util.module_from_spec(_spec)
assert _spec and _spec.loader
_spec.loader.exec_module(_validator)


def build_plan(evidence: dict, allowed_repository: str, allowed_commit: str) -> dict:
    errors = _validator.validate_evidence(evidence)
    if errors:
        raise ValueError("provider evidence rejected: " + "; ".join(errors))
    if evidence["repository_url"] != allowed_repository:
        raise ValueError("repository_url does not exactly match the explicit repository allowlist")
    if evidence["commit"] != allowed_commit:
        raise ValueError("commit does not exactly match the explicit immutable commit allowlist")
    return {
        "schema_version": "1.0",
        "engine": "offline-provider-acquisition-plan",
        "provider": evidence["provider"],
        "repository_url": evidence["repository_url"],
        "observed_ref": evidence["observed_ref"],
        "expected_commit": evidence["commit"],
        "archive_url": evidence["archive_url"],
        "observed_at": evidence["observed_at"],
        "allowlist": {
            "repository_exact_match": True,
            "immutable_commit_exact_match": True
        },
        "transport_policy": {
            "network_access_enabled": False,
            "credentials_enabled": False,
            "redirects_enabled": False,
            "maximum_response_bytes": None,
            "request_timeout_seconds": None
        },
        "execution_policy": {
            "archive_extraction_enabled": False,
            "source_execution_enabled": False,
            "repository_writes_enabled": False,
            "mirror_propagation_enabled": False
        },
        "required_next_gates": [
            "fixed provider API origin and endpoint policy",
            "bounded response size and timeout",
            "same-origin redirect policy",
            "read-only provider permissions",
            "archive commit correspondence verification",
            "independent source archive digest",
            "license and provenance review"
        ],
        "status": "plan_validated_not_executed"
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("evidence", help="validated provider evidence JSON")
    parser.add_argument("--allow-repository", required=True,
                        help="exact canonical repository URL explicitly approved for acquisition")
    parser.add_argument("--allow-commit", required=True,
                        help="exact full immutable commit ID explicitly approved for acquisition")
    args = parser.parse_args()
    try:
        evidence = json.loads(Path(args.evidence).read_text(encoding="utf-8"))
        plan = build_plan(evidence, args.allow_repository, args.allow_commit)
    except (OSError, json.JSONDecodeError, ValueError) as exc:
        print(f"provider-acquisition-plan: rejected ({exc})", file=sys.stderr)
        return 1
    print(json.dumps(plan, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
