#!/usr/bin/env python3
"""Normalize workflow-schema validator evidence into one revision-pinned result.

This reporter composes results from existing YAML/schema/policy validators. It
does not parse workflows itself or replace GAVI, PyYAML, or repository guards.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

FULL_SHA = re.compile(r"^[0-9a-fA-F]{40,64}$")
LAYERS = {"yaml_syntax", "upstream_schema", "local_policy", "reusable_contract", "provider_acceptance"}
STATUSES = {"valid", "invalid", "inconclusive", "unsupported", "not_run"}


def evaluate(snapshot: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(snapshot, dict):
        raise ValueError("snapshot must be an object")
    repository = snapshot.get("repository")
    revision = snapshot.get("revision")
    if not isinstance(repository, str) or not repository.strip():
        raise ValueError("repository must be a non-empty string")
    if not isinstance(revision, str) or not FULL_SHA.fullmatch(revision):
        raise ValueError("revision must be a full 40-64 character hexadecimal commit SHA")
    validators = snapshot.get("validators")
    if not isinstance(validators, list) or not validators:
        raise ValueError("validators must be a non-empty list")
    coverage_complete = snapshot.get("coverage_complete", False)
    if not isinstance(coverage_complete, bool):
        raise ValueError("coverage_complete must be boolean")

    normalized = []
    seen = set()
    for item in validators:
        if not isinstance(item, dict):
            raise ValueError("each validator result must be an object")
        validator_id = item.get("id")
        version = item.get("version")
        layer = item.get("layer")
        status = item.get("status")
        if not isinstance(validator_id, str) or not validator_id.strip():
            raise ValueError("validator id must be a non-empty string")
        if validator_id in seen:
            raise ValueError(f"duplicate validator id: {validator_id}")
        seen.add(validator_id)
        if not isinstance(version, str) or not version.strip():
            raise ValueError(f"validator {validator_id} must declare a version")
        if layer not in LAYERS:
            raise ValueError(f"validator {validator_id} has unsupported layer")
        if status not in STATUSES:
            raise ValueError(f"validator {validator_id} has unsupported status")
        files = item.get("files", [])
        findings = item.get("findings", [])
        if not isinstance(files, list) or any(not isinstance(x, str) for x in files):
            raise ValueError(f"validator {validator_id} files must be a list of paths")
        if not isinstance(findings, list) or any(not isinstance(x, dict) for x in findings):
            raise ValueError(f"validator {validator_id} findings must be a list of objects")
        normalized.append({
            "id": validator_id,
            "version": version,
            "layer": layer,
            "status": status,
            "schema_ref": item.get("schema_ref"),
            "files": sorted(set(files)),
            "findings": findings,
            "source_ref": item.get("source_ref"),
        })

    normalized.sort(key=lambda x: (x["layer"], x["id"]))
    statuses = [item["status"] for item in normalized]
    if "invalid" in statuses:
        state = "invalid"
    elif not coverage_complete or any(s != "valid" for s in statuses):
        state = "inconclusive"
    else:
        state = "valid"

    provider = [x for x in normalized if x["layer"] == "provider_acceptance"]
    provider_state = "not_assessed"
    if provider:
        if all(x["status"] == "valid" for x in provider):
            provider_state = "accepted"
        elif any(x["status"] == "invalid" for x in provider):
            provider_state = "rejected"
        else:
            provider_state = "unknown"

    return {
        "contract_version": "1.0",
        "engine": "validation.workflow-schema",
        "repository": repository,
        "revision": revision.lower(),
        "state": state,
        "provider_acceptance": provider_state,
        "coverage_complete": coverage_complete,
        "validators": normalized,
        "limitations": [
            "This evaluator normalizes captured validator results; it does not parse or validate workflow files itself.",
            "Upstream schema and local policy validators remain the authorities for their respective layers.",
            "Local validity does not establish provider acceptance or successful workflow execution.",
        ],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path, help="Captured workflow-schema validator evidence JSON")
    parser.add_argument("--output", type=Path, help="Write result JSON to this path")
    args = parser.parse_args()
    try:
        result = evaluate(json.loads(args.input.read_text(encoding="utf-8")))
    except (OSError, json.JSONDecodeError, ValueError) as exc:
        print(f"workflow-schema: {exc}", file=sys.stderr)
        return 2
    rendered = json.dumps(result, indent=2, sort_keys=True) + "\n"
    if args.output:
        args.output.write_text(rendered, encoding="utf-8")
    else:
        sys.stdout.write(rendered)
    return 0 if result["state"] == "valid" else 1


if __name__ == "__main__":
    raise SystemExit(main())
