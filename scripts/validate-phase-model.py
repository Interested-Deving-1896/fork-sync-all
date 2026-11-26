#!/usr/bin/env python3
"""Validate Phase Model JSON fixtures against schema and semantic rules."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from phase_model import PhaseModelError, parse_phase_document  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--schema", default=str(ROOT / "schema/phase-model.schema.json"))
    parser.add_argument(
        "--fixtures",
        nargs="*",
        default=[
            str(ROOT / "tests/fixtures/phase-model/valid-phase-contract.json"),
            str(ROOT / "tests/fixtures/phase-model/valid-phase-execution-record.json"),
        ],
    )
    args = parser.parse_args()
    try:
        import jsonschema
        schema = json.loads(Path(args.schema).read_text(encoding="utf-8"))
        jsonschema.Draft202012Validator.check_schema(schema)
        validator = jsonschema.Draft202012Validator(schema, format_checker=jsonschema.FormatChecker())
        for filename in args.fixtures:
            raw = Path(filename).read_text(encoding="utf-8")
            value = parse_phase_document(raw)
            validator.validate(value)
            print(f"PASS {filename}")
    except (OSError, json.JSONDecodeError, jsonschema.exceptions.SchemaError,
            jsonschema.exceptions.ValidationError, PhaseModelError) as exc:
        print(f"FAIL: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
