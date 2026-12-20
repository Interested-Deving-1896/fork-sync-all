#!/usr/bin/env python3
"""Validate ARTEX offline JSON contracts against Draft 2020-12 and adversarial cases."""
from __future__ import annotations

import copy
import json
from pathlib import Path

from jsonschema import Draft202012Validator, FormatChecker

ROOT = Path(__file__).resolve().parents[1]
SCHEMAS = ROOT / "schema"
FIXTURES = ROOT / "tests" / "fixtures"


def load(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def assert_rejected(validator, instance, label: str):
    if not list(validator.iter_errors(instance)):
        raise AssertionError(f"adversarial instance unexpectedly accepted: {label}")


def main() -> None:
    cases = (
        ("artex-capability-descriptor-v1.schema.json", "artex-capability.valid.json"),
        ("artex-evidence-import-v1.schema.json", "artex-evidence.valid.json"),
    )
    validators = {}
    for schema_name, fixture_name in cases:
        schema = load(SCHEMAS / schema_name)
        Draft202012Validator.check_schema(schema)
        validator = Draft202012Validator(schema, format_checker=FormatChecker())
        fixture = load(FIXTURES / fixture_name)
        errors = list(validator.iter_errors(fixture))
        if errors:
            raise AssertionError(f"{fixture_name} rejected: {errors[0].message}")
        validators[schema_name] = validator

    capability = load(FIXTURES / "artex-capability.valid.json")
    capability_validator = validators[cases[0][0]]
    mutated = copy.deepcopy(capability)
    mutated["execution_posture"]["active_assessment"] = True
    assert_rejected(capability_validator, mutated, "active assessment enabled")
    mutated = copy.deepcopy(capability)
    mutated["unexpected"] = "not allowed"
    assert_rejected(capability_validator, mutated, "unknown top-level field")
    mutated = copy.deepcopy(capability)
    mutated["source"]["revision"] = "main"
    assert_rejected(capability_validator, mutated, "moving source reference")

    evidence = load(FIXTURES / "artex-evidence.valid.json")
    evidence_validator = validators[cases[1][0]]
    mutated = copy.deepcopy(evidence)
    mutated["assessment"]["started_at"] = "2026-01-01T00:00:00"
    assert_rejected(evidence_validator, mutated, "timestamp without timezone")
    mutated = copy.deepcopy(evidence)
    mutated["evidence"]["bdfs_uri"] = "bdfs://security-assessments/../secret"
    assert_rejected(evidence_validator, mutated, "BDFS path traversal")
    mutated = copy.deepcopy(evidence)
    mutated["trust"]["state"] = "verified"
    assert_rejected(evidence_validator, mutated, "external trust upgrade")
    mutated = copy.deepcopy(evidence)
    mutated["evidence"]["sha256"] = "0" * 63
    assert_rejected(evidence_validator, mutated, "malformed digest")
    mutated = copy.deepcopy(evidence)
    mutated["assessment"]["target_scope"] = ["x" * 513]
    assert_rejected(evidence_validator, mutated, "oversized target scope field")
    mutated = copy.deepcopy(evidence)
    mutated["extra"] = True
    assert_rejected(evidence_validator, mutated, "unknown evidence field")

    print("ARTEX Draft 2020-12 schemas and adversarial fixtures passed.")


if __name__ == "__main__":
    main()
