"""Validate provider-verification schemas against offline fixtures and evaluator outputs."""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

from jsonschema import Draft202012Validator, FormatChecker
from referencing import Registry, Resource

ROOT = Path(__file__).resolve().parents[1]
SCHEMA_DIR = ROOT / "schema"
FIXTURE_DIR = ROOT / "tests" / "fixtures" / "provider-verification"
sys_path = str(ROOT / "scripts")
import sys
if sys_path not in sys.path:
    sys.path.insert(0, sys_path)
import provider_verification as pv


def load_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def main() -> None:
    schema_paths = sorted(SCHEMA_DIR.glob("provider-*.schema.json")) + [
        SCHEMA_DIR / "mirror-parity.schema.json"
    ]
    schemas = {path.name: load_json(path) for path in schema_paths}
    registry = Registry().with_resources(
        (schema["$id"], Resource.from_contents(schema))
        for schema in schemas.values()
    )
    validators = {}
    for name, schema in schemas.items():
        Draft202012Validator.check_schema(schema)
        validators[name] = Draft202012Validator(
            schema, registry=registry, format_checker=FormatChecker()
        )
        print(f"valid Draft 2020-12 schema: {name}")

    def validate(name, instance, label):
        errors = sorted(
            validators[name].iter_errors(instance),
            key=lambda error: list(map(str, error.absolute_path)),
        )
        if errors:
            details = "; ".join(
                f"{label} at /{'/'.join(map(str, error.absolute_path))}: {error.message}"
                for error in errors
            )
            raise SystemExit(details)
        print(f"schema instance valid: {label} ({name})")

    for fixture_path in sorted(FIXTURE_DIR.glob("*.json")):
        fixture = load_json(fixture_path)
        identity_input = {
            key: fixture[key]
            for key in ("provider", "host", "namespace", "repository")
        }
        identity = pv.normalize_identity(identity_input)
        validate("provider-identity.schema.json", identity, fixture_path.stem + " identity")

        observation_input = fixture["observation"]
        observation = {
            "schema_version": "1.0",
            "identity": identity,
            "observed_at": observation_input["observed_at"],
            "permission_state": observation_input["permission_state"],
            "coverage_complete": observation_input["coverage_complete"],
            "pagination_complete": observation_input["pagination_complete"],
            "evidence_refs": observation_input["evidence_refs"],
            "collector_version": "offline-fixture-1.0",
        }
        validate(
            "provider-observation.schema.json",
            observation,
            fixture_path.stem + " observation",
        )

        request = {
            "schema_version": "1.0",
            "identity": {
                key: identity[key]
                for key in ("provider", "host", "namespace", "repository")
            },
            "required_checks": fixture["required_checks"],
            "checks": fixture["checks"],
            "observation": {
                key: observation_input[key]
                for key in (
                    "observed_at",
                    "permission_state",
                    "coverage_complete",
                    "pagination_complete",
                    "evidence_refs",
                )
            },
            "mapping_match": fixture["mapping_match"],
            "identity_ambiguous": fixture["identity_ambiguous"],
        }
        request["observation"]["identity"] = identity
        validate(
            "provider-verification.schema.json",
            request,
            fixture_path.stem + " request",
        )
        result = pv.evaluate_verification(
            request,
            now=datetime(2026, 12, 16, 12, 5, tzinfo=timezone.utc),
        )
        validate(
            "provider-verification-result.schema.json",
            result,
            fixture_path.stem + " verification result",
        )

    oid_a, oid_b = "a" * 40, "b" * 40
    source = {
        "revision": "c" * 40,
        "coverage_complete": True,
        "pagination_complete": True,
        "refs": {"refs/heads/main": oid_a},
    }
    target = {
        "revision": "d" * 40,
        "coverage_complete": True,
        "pagination_complete": True,
        "refs": {"refs/heads/main": oid_a},
    }
    parity = pv.compare_mirror_parity(
        source,
        target,
        {"edge_id": "offline-fixture-edge", "required_refs": ["refs/heads/main"]},
    )
    validate("mirror-parity.schema.json", parity, "equal-ref parity result")

    mismatch_target = {**target, "refs": {"refs/heads/main": oid_b}}
    mismatch = pv.compare_mirror_parity(
        source,
        mismatch_target,
        {"edge_id": "offline-fixture-edge", "required_refs": ["refs/heads/main"]},
    )
    validate("mirror-parity.schema.json", mismatch, "ref-mismatch parity finding")


if __name__ == "__main__":
    main()
