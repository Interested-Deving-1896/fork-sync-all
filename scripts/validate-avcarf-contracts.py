#!/usr/bin/env python3
"""Validate AVCARF Draft 2020-12 schemas and the qualification catalog.

This is contract validation only. It does not execute reconciliation fixtures.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

from jsonschema import Draft202012Validator

ROOT = Path(__file__).resolve().parents[1]
SCHEMA_DIR = ROOT / "schemas"
FIXTURE_DIR = ROOT / "tests" / "fixtures"

SCHEMA_FILES = {
    "request": SCHEMA_DIR / "avcarf-request.schema.json",
    "result": SCHEMA_DIR / "avcarf-result.schema.json",
    "catalog": SCHEMA_DIR / "avcarf-qualification-catalog.schema.json",
}
FIXTURE_FILE = FIXTURE_DIR / "avcarf-qualification-catalog.json"


def load_json(path: Path):
    try:
        with path.open("r", encoding="utf-8") as stream:
            return json.load(stream)
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"{path.relative_to(ROOT)}: {exc}") from exc


def main() -> int:
    schemas = {}
    for name, path in SCHEMA_FILES.items():
        schema = load_json(path)
        if schema.get("$schema") != "https://json-schema.org/draft/2020-12/schema":
            raise ValueError(f"{path.relative_to(ROOT)} does not declare Draft 2020-12")
        Draft202012Validator.check_schema(schema)
        schemas[name] = schema
        print(f"PASS schema meta-validation: {path.relative_to(ROOT)}")

    fixture = load_json(FIXTURE_FILE)
    Draft202012Validator(schemas["catalog"]).validate(fixture)
    print(f"PASS fixture validation: {FIXTURE_FILE.relative_to(ROOT)}")

    # This catalog is deliberately a specification, not an execution report.
    if fixture.get("status") != "specification_only_not_executed":
        raise ValueError("qualification catalog must remain specification_only_not_executed")
    if fixture.get("execution_authorized") is not False:
        raise ValueError("qualification catalog must not authorize fixture execution")

    fixture_ids = list(fixture["fixtures"])  # catalog entries are keyed by their unique fixture IDs
    if len(fixture_ids) != len(set(fixture_ids)):
        raise ValueError("qualification fixture IDs must be unique")

    print(
        f"PASS catalog invariants: {len(fixture_ids)} unique scenarios; "
        "execution remains unauthorized and unclaimed"
    )
    print("AVCARF contract validation passed; reconciliation behavior was not executed.")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (ValueError, KeyError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        raise SystemExit(1)
