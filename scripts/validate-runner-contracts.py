#!/usr/bin/env python3
"""Validate FSA runner and memory-citation contracts."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import yaml
from jsonschema import Draft202012Validator

ROOT = Path(__file__).resolve().parents[1]


def load_json(path: Path):
    with path.open(encoding="utf-8") as stream:
        return json.load(stream)


def validate_schema_document(path: Path) -> dict:
    schema = load_json(path)
    Draft202012Validator.check_schema(schema)
    return schema


def validate_profiles() -> list[str]:
    profile_path = ROOT / "config/runner-profiles.yml"
    schema_path = ROOT / "schema/runner-profiles.schema.json"
    schema = validate_schema_document(schema_path)
    with profile_path.open(encoding="utf-8") as stream:
        instance = yaml.safe_load(stream)
    errors = sorted(
        Draft202012Validator(schema).iter_errors(instance),
        key=lambda error: (list(map(str, error.absolute_path)), error.message),
    )
    messages = [
        f"{profile_path.relative_to(ROOT)}:{'/'.join(map(str, error.absolute_path)) or '<root>'}: {error.message}"
        for error in errors
    ]
    profiles = instance.get("profiles", {}) if isinstance(instance, dict) else {}
    for name, profile in profiles.items():
        fallback = profile.get("fallback") if isinstance(profile, dict) else None
        # "none" is the catalogue's explicit no-fallback sentinel.
        if fallback not in (None, "none") and fallback not in profiles:
            messages.append(f"{profile_path.relative_to(ROOT)}: profile {name!r} references unknown fallback {fallback!r}")
    return messages


def main() -> int:
    try:
        validate_schema_document(ROOT / "schema/runner-profiles.schema.json")
        validate_schema_document(ROOT / "schema/runner-execution-contract.schema.json")
        validate_schema_document(ROOT / "schema/memory-citation.schema.json")
        errors = validate_profiles()
    except Exception as exc:
        print(f"contract validation failed: {exc}", file=sys.stderr)
        return 1
    if errors:
        print("\\n".join(errors), file=sys.stderr)
        return 1
    print("Runner profiles, runner execution contracts, and memory citation schema are valid.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
