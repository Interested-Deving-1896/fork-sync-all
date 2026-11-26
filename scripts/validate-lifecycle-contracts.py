#!/usr/bin/env python3
"""Validate offline FSA lifecycle contract fixtures without provider access."""

import json
import sys
from pathlib import Path

ALLOWED_TYPES = {
    "enrollment",
    "preservation-reference",
    "reconciliation-result",
    "consolidation-plan",
}


def validate_record(record):
    errors = []
    kind = record.get("contract_type")
    if kind not in ALLOWED_TYPES:
        return ["unknown contract_type"]
    if record.get("schema_version") != 1:
        errors.append("schema_version must equal 1")

    if kind != "consolidation-plan":
        resource = record.get("resource", {})
        for field in ("provider", "instance", "namespace", "project", "stable_id"):
            if not isinstance(resource.get(field), str) or not resource[field].strip():
                errors.append(f"resource.{field} must be a non-empty string")

    if kind == "enrollment":
        if record.get("state") == "enrolled" and not record.get("evidence"):
            errors.append("enrolled state requires evidence")
        authorization = record.get("authorization", {})
        if authorization.get("grants_write") is not False:
            errors.append("enrollment must never grant write authority")
        if record.get("state") in {"discovered", "enrollment-proposed", "pending-review"} and (
            record.get("approved_capabilities") or record.get("permitted_operations")
        ):
            errors.append("discovery/proposal states cannot carry approved capabilities or operations")
        if record.get("state") == "enrolled" and not record.get("policy_version"):
            errors.append("enrolled state requires a policy version")

    elif kind == "preservation-reference":
        checkpoint = record.get("checkpoint", {})
        if checkpoint.get("engine") != "FSA-1126-Checkpoint-Engine":
            errors.append("preservation must reference the canonical #1126 Checkpoint Engine")
        if checkpoint.get("verified") is not True:
            errors.append("preservation reference must point to a verified checkpoint")
        digest = checkpoint.get("content_digest", "")
        if checkpoint.get("digest_algorithm") != "sha256" or len(digest) != 64 or any(c not in "0123456789abcdef" for c in digest):
            errors.append("checkpoint content_digest must be a lowercase SHA-256 digest")
        if record.get("restore_policy") not in {"proposal-only", "separately-authorized"}:
            errors.append("restore must remain proposal-only or separately authorized")

    elif kind == "reconciliation-result":
        coverage = record.get("coverage", {})
        complete = coverage.get("complete") is True
        if record.get("status") == "converged" and (
            not complete or coverage.get("unresolved", 0) != 0 or coverage.get("observed") != coverage.get("expected")
        ):
            errors.append("converged requires complete coverage, zero unresolved items, and observed == expected")
        if record.get("status") in {"missing", "unchanged", "converged"} and not complete:
            errors.append("incomplete coverage cannot assert absence, unchanged state, or convergence")
        if record.get("mutations_performed") is not False:
            errors.append("reconciliation contract is read-only; mutations_performed must be false")

    elif kind == "consolidation-plan":
        if record.get("mode") != "dry-run":
            errors.append("Phase 1 consolidation plans must use dry-run mode")
        if record.get("provenance_preserved") is not True:
            errors.append("consolidation must preserve provenance")
        inputs = record.get("inputs", [])
        if not isinstance(inputs, list) or len(inputs) < 2 or len(set(inputs)) != len(inputs):
            errors.append("consolidation requires at least two distinct inputs")
        mappings = record.get("mappings", [])
        mapped = {item.get("source") for item in mappings if isinstance(item, dict)}
        if not set(inputs).issubset(mapped):
            errors.append("every input must have a source-to-result mapping")
        if record.get("conflicts") and record.get("human_owned_content_policy") != "conflict-requires-review":
            errors.append("conflicts require human review; no automatic winner selection")

    return errors


def main(argv):
    if len(argv) != 2:
        print(f"usage: {Path(argv[0]).name} FIXTURE_DIRECTORY", file=sys.stderr)
        return 2
    root = Path(argv[1])
    files = sorted(root.glob("*.json"))
    if not files:
        print(f"no JSON fixtures found in {root}", file=sys.stderr)
        return 2
    failed = 0
    for path in files:
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            print(f"FAIL {path.name}: {exc}")
            failed += 1
            continue
        records = payload if isinstance(payload, list) else [payload]
        for index, record in enumerate(records):
            errors = validate_record(record)
            if errors:
                failed += 1
                for error in errors:
                    print(f"FAIL {path.name}[{index}]: {error}")
            else:
                print(f"PASS {path.name}[{index}]: {record.get('contract_type')}")
    print(f"Validated {len(files)} fixture file(s); failures={failed}")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
