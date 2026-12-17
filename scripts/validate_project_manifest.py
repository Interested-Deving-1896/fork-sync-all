#!/usr/bin/env python3
"""Validate a project-assembly manifest; never authorizes external actions."""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

import yaml
from jsonschema import Draft202012Validator


def validate_manifest(manifest: object, schema: object) -> list[str]:
    errors: list[str] = []
    validator = Draft202012Validator(schema)
    for error in sorted(validator.iter_errors(manifest), key=lambda item: list(map(str, item.path))):
        where = ".".join(str(part) for part in error.absolute_path) or "<root>"
        errors.append(f"schema: {where}: {error.message}")
    if not isinstance(manifest, dict):
        return errors

    project = manifest.get("project", {})
    if isinstance(project, dict) and project.get("status") not in {"proposal", "draft", "review"}:
        errors.append("project status must remain proposal, draft, or review")

    workstreams = manifest.get("workstreams", [])
    seen: set[str] = set()
    if isinstance(workstreams, list):
        for index, item in enumerate(workstreams):
            if not isinstance(item, dict):
                continue
            identifier = item.get("id")
            if isinstance(identifier, str):
                if identifier in seen:
                    errors.append(f"workstreams[{index}]: duplicate id {identifier!r}")
                seen.add(identifier)
            if item.get("human_review_required") is not True:
                errors.append(f"workstreams[{index}]: human review must remain required")
            if item.get("status") in {"approved", "active", "operational", "executing", "complete"}:
                errors.append(f"workstreams[{index}]: operational status is prohibited in a planning manifest")

    safeguards = manifest.get("safeguards", {})
    if isinstance(safeguards, dict):
        required = (
            "no_membership_data", "no_donor_data", "no_campaign_finance",
            "no_candidate_endorsement", "no_legal_registration",
            "no_automatic_merge", "read_only_planning",
        )
        for key in required:
            if safeguards.get(key) is not True:
                errors.append(f"safeguards.{key} must be true")
    return errors


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", required=True)
    parser.add_argument("--schema", default="schemas/project-assembly-manifest.schema.json")
    args = parser.parse_args()
    try:
        manifest = yaml.safe_load(Path(args.manifest).read_text(encoding="utf-8"))
        schema = json.loads(Path(args.schema).read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError, yaml.YAMLError) as exc:
        print(f"Unable to read project manifest: {exc}", file=sys.stderr)
        return 2
    errors = validate_manifest(manifest, schema)
    if errors:
        for error in errors:
            print(f"ERROR: {error}", file=sys.stderr)
        print(f"Project manifest rejected ({len(errors)} error(s)).", file=sys.stderr)
        return 1
    print(f"Project manifest valid: {args.manifest}")
    print("Validation is structural only; no external action or project approval was performed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
