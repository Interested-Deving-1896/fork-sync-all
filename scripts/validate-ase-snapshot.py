#!/usr/bin/env python3
"""Validate an ASE snapshot against the published Draft 2020-12 schema."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

from jsonschema import Draft202012Validator, FormatChecker


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_SCHEMA = ROOT / "schemas" / "agnostic-sync-snapshot.schema.json"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("snapshot", type=Path, help="JSON snapshot to validate")
    parser.add_argument(
        "--schema", type=Path, default=DEFAULT_SCHEMA,
        help="JSON Schema file (defaults to the repository ASE snapshot schema)",
    )
    args = parser.parse_args(argv)

    try:
        schema = json.loads(args.schema.read_text(encoding="utf-8"))
        snapshot = json.loads(args.snapshot.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        print(f"validate-ase-snapshot: cannot read JSON input: {exc}", file=sys.stderr)
        return 2

    try:
        Draft202012Validator.check_schema(schema)
        validator = Draft202012Validator(schema, format_checker=FormatChecker())
        errors = sorted(validator.iter_errors(snapshot), key=lambda error: list(map(str, error.absolute_path)))
    except Exception as exc:
        print(f"validate-ase-snapshot: invalid schema or validator error: {exc}", file=sys.stderr)
        return 2

    if errors:
        for error in errors:
            location = ".".join(str(part) for part in error.absolute_path) or "$"
            print(f"validate-ase-snapshot: {location}: {error.message}", file=sys.stderr)
        return 1

    print(f"validate-ase-snapshot: {args.snapshot} conforms to {args.schema}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
