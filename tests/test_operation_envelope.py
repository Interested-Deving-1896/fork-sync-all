"""Tests for the provider-neutral operation envelope contract."""
import importlib.util
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location(
    "operation_envelope", ROOT / "scripts" / "operation_envelope.py"
)
module = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = module
SPEC.loader.exec_module(module)


def sample():
    return {
        "schema_version": "1.0",
        "operation_id": "op-001",
        "correlation_id": "corr-001",
        "idempotency_key": "idem-001",
        "operation": "workflow.dispatch",
        "provider": "github",
        "target": {"repository": "owner/repo", "workflow": "ci.yml", "ref": "main"},
        "revision": "a" * 40,
        "preconditions": ["authorization must be granted separately"],
        "postconditions": ["exact workflow run is independently read back"],
        "evidence_requirements": ["provider execution id", "verified run conclusion"],
        "created_at": "2026-11-25T08:00:00-07:00",
    }


def test_valid_envelope_has_stable_digest_and_canonical_json():
    first = module.validate_envelope(sample())
    second = module.validate_envelope(dict(reversed(list(sample().items()))))
    assert first.plan_digest == second.plan_digest
    assert json.loads(first.canonical_json)["plan_digest"] == first.plan_digest
    assert first.as_dict()["operation_id"] == "op-001"


def test_supplied_digest_is_verified_not_trusted():
    payload = sample()
    payload["plan_digest"] = "0" * 64
    try:
        module.validate_envelope(payload)
        assert False, "mismatched digest must fail"
    except module.EnvelopeError:
        pass


def test_missing_and_unknown_fields_fail_closed():
    payload = sample()
    del payload["idempotency_key"]
    try:
        module.validate_envelope(payload)
        assert False, "missing field must fail"
    except module.EnvelopeError:
        pass
    payload = sample()
    payload["dispatch_anyway"] = True
    try:
        module.validate_envelope(payload)
        assert False, "unknown field must fail"
    except module.EnvelopeError:
        pass


def test_malformed_json_and_non_object_json_fail_closed():
    for raw in ("{broken", "[]", "null", ""):
        try:
            module.parse_envelope(raw)
            assert False, "invalid JSON input must fail"
        except module.EnvelopeError:
            pass


def test_secret_fields_and_token_like_values_are_rejected():
    payload = sample()
    payload["target"]["access_token"] = "never-store-this"
    try:
        module.validate_envelope(payload)
        assert False, "secret-bearing fields must fail"
    except module.EnvelopeError:
        pass
    payload = sample()
    payload["target"]["note"] = "ghp_" + "A" * 30
    try:
        module.validate_envelope(payload)
        assert False, "credential-like values must fail"
    except module.EnvelopeError:
        pass


def test_bad_timestamp_and_empty_target_fail():
    payload = sample()
    payload["created_at"] = "tomorrow"
    try:
        module.validate_envelope(payload)
        assert False, "invalid timestamp must fail"
    except module.EnvelopeError:
        pass
    payload = sample()
    payload["target"] = {}
    try:
        module.validate_envelope(payload)
        assert False, "empty target must fail"
    except module.EnvelopeError:
        pass


def test_timezone_is_required_and_duplicate_json_keys_fail():
    payload = sample()
    payload["created_at"] = "2026-11-25T08:00:00"
    try:
        module.validate_envelope(payload)
        assert False, "timezone-less timestamp must fail"
    except module.EnvelopeError:
        pass
    duplicate = json.dumps(sample()).replace('"operation_id": "op-001"', '"operation_id": "op-001", "operation_id": "op-002"')
    try:
        module.parse_envelope(duplicate)
        assert False, "duplicate JSON keys must fail"
    except module.EnvelopeError:
        pass
