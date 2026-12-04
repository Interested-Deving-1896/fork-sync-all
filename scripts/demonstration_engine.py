#!/usr/bin/env python3
"""Validate reproducible demonstration records without executing demonstrations."""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any, Mapping

_SHA = re.compile(r"^[0-9a-f]{40}$")
_REQUIRED = ("demo_id", "claim", "source_revision", "environment", "procedure",
             "expected", "observed", "evidence", "limitations")


def assess_demonstration(record: Mapping[str, Any]) -> dict[str, Any]:
    errors: list[str] = []
    warnings: list[str] = []
    for key in _REQUIRED:
        if key not in record:
            errors.append(f"missing required field: {key}")
    revision = record.get("source_revision")
    if not isinstance(revision, dict) or not _SHA.fullmatch(str(revision.get("commit", ""))):
        errors.append("source_revision.commit must be an immutable 40-character commit SHA")
    for key in ("environment", "procedure", "expected", "observed", "evidence", "limitations"):
        value = record.get(key)
        if not isinstance(value, (dict, list)) or not value:
            errors.append(f"{key} must be a non-empty object or array")
    if isinstance(record.get("evidence"), list):
        for index, item in enumerate(record["evidence"]):
            if not isinstance(item, dict) or not item.get("reference") or not item.get("digest"):
                errors.append(f"evidence[{index}] requires reference and digest")
    if isinstance(record.get("limitations"), list) and not record["limitations"]:
        warnings.append("LIMITATIONS_NOT_DECLARED")
    expected = record.get("expected")
    observed = record.get("observed")
    if isinstance(expected, dict) and isinstance(observed, dict) and expected != observed:
        outcome = "mismatch"
    elif not errors:
        outcome = "observations_match"
    else:
        outcome = "inconclusive"

    # A record is untrusted input: a caller-supplied "verified" string or
    # verifier object cannot authenticate itself. Independent verification is
    # deliberately left to a separately trusted verifier integration.
    claimed_verification = record.get("verification", "unverified")
    if claimed_verification == "verified":
        warnings.append("UNTRUSTED_VERIFICATION_CLAIM_IGNORED")
    warnings.append("DEMONSTRATION_IS_NOT_INDEPENDENTLY_VERIFIED")
    return {
        "schema_version": "1.0",
        "demo_id": record.get("demo_id"),
        "claim": record.get("claim"),
        "outcome": outcome,
        "verification": "unverified",
        "claimed_verification": claimed_verification,
        "errors": errors,
        "warnings": warnings,
        "distinctions": {
            "declared_intent": "present" if record.get("claim") else "missing",
            "implementation": record.get("implementation_state", "unknown"),
            "observed_behavior": "present" if isinstance(observed, dict) else "missing",
            "verified_outcome": "not_established",
        },
        "execution": {"demonstration_executed": False, "network_accessed": False,
                      "mutation_enabled": False},
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input")
    parser.add_argument("--output")
    args = parser.parse_args()
    try:
        record = json.loads(Path(args.input).read_text(encoding="utf-8"))
        report = assess_demonstration(record)
        rendered = json.dumps(report, indent=2, sort_keys=True) + "\n"
    except (OSError, json.JSONDecodeError) as exc:
        print(f"demonstration-engine: rejected: {exc}", file=sys.stderr)
        return 1
    if args.output:
        Path(args.output).write_text(rendered, encoding="utf-8")
    else:
        sys.stdout.write(rendered)
    return 0 if not report["errors"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
