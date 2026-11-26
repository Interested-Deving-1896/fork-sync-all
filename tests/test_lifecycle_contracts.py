"""Offline safety tests for FSA lifecycle contracts."""

import importlib.util
import json
from pathlib import Path

import jsonschema

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "validate-lifecycle-contracts.py"
FIXTURES = ROOT / "tests" / "fixtures" / "lifecycle"

spec = importlib.util.spec_from_file_location("lifecycle_validator", SCRIPT)
validator = importlib.util.module_from_spec(spec)
spec.loader.exec_module(validator)


def load_records():
    return json.loads((FIXTURES / "valid-contracts.json").read_text(encoding="utf-8"))


def test_offline_fixture_set_is_valid():
    for record in load_records():
        assert validator.validate_record(record) == []


def test_json_schema_accepts_each_contract_type():
    schema = json.loads((ROOT / "schema" / "fsa-lifecycle-contracts.schema.json").read_text(encoding="utf-8"))
    jsonschema.Draft202012Validator.check_schema(schema)
    check = jsonschema.Draft202012Validator(schema, format_checker=jsonschema.FormatChecker())
    for record in load_records():
        check.validate(record)


def test_discovery_does_not_enroll_or_authorize():
    record = load_records()[0]
    record["state"] = "discovered"
    record["approved_capabilities"] = ["write"]
    record["permitted_operations"] = ["push"]
    assert any("cannot carry approved" in error for error in validator.validate_record(record))
    record["approved_capabilities"] = []
    record["permitted_operations"] = []
    record["authorization"]["grants_write"] = True
    assert any("never grant write" in error for error in validator.validate_record(record))


def test_enrollment_is_not_authorization():
    record = load_records()[0]
    record["state"] = "enrolled"
    record["approved_capabilities"] = ["inventory"]
    record["policy_version"] = "policy-v1"
    record["authorization"]["grants_write"] = True
    assert any("never grant write" in error for error in validator.validate_record(record))


def test_unverified_or_noncanonical_checkpoint_is_rejected():
    record = load_records()[1]
    record["checkpoint"]["verified"] = False
    record["checkpoint"]["engine"] = "local-backup"
    errors = validator.validate_record(record)
    assert any("canonical #1126" in error for error in errors)
    assert any("verified checkpoint" in error for error in errors)


def test_bad_digest_is_rejected():
    record = load_records()[1]
    record["checkpoint"]["content_digest"] = "not-a-digest"
    assert any("SHA-256" in error for error in validator.validate_record(record))


def test_partial_observation_cannot_be_converged_or_missing():
    record = load_records()[2]
    record["status"] = "converged"
    assert any("converged requires complete coverage" in error for error in validator.validate_record(record))
    record["status"] = "missing"
    assert any("incomplete coverage" in error for error in validator.validate_record(record))


def test_reconciliation_never_mutates():
    record = load_records()[2]
    record["mutations_performed"] = True
    assert any("read-only" in error for error in validator.validate_record(record))


def test_consolidation_requires_dry_run_and_provenance():
    record = load_records()[3]
    record["mode"] = "execute"
    record["provenance_preserved"] = False
    errors = validator.validate_record(record)
    assert any("dry-run" in error for error in errors)
    assert any("preserve provenance" in error for error in errors)


def test_every_consolidation_input_needs_mapping():
    record = load_records()[3]
    record["mappings"] = record["mappings"][:1]
    assert any("every input" in error for error in validator.validate_record(record))


def test_conflicts_cannot_be_silently_resolved():
    record = load_records()[3]
    record["human_owned_content_policy"] = "preserve"
    assert any("human review" in error for error in validator.validate_record(record))


def test_cli_validates_fixture_directory():
    import subprocess
    result = subprocess.run(
        ["python3", str(SCRIPT), str(FIXTURES)],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert "failures=0" in result.stdout
