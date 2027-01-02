"""Tests for offline shared-overlay audit-record digest verification."""
import importlib.util
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location(
    "shared_overlay_audit_verify", ROOT / "scripts" / "shared_overlay_audit_verify.py"
)
V = importlib.util.module_from_spec(SPEC)
assert SPEC and SPEC.loader
SPEC.loader.exec_module(V)


def record():
    value = {
        "schema_version": 1,
        "repository": "owner/repo",
        "pull_request_number": 7,
        "outcome": "success_review_required",
        "checks": [],
        "statuses": [],
    }
    canonical = json.dumps(value, sort_keys=True, separators=(",", ":")).encode("utf-8")
    value["record_sha256"] = hashlib.sha256(canonical).hexdigest()
    return value


def test_valid_record_verifies():
    value = record()
    assert V.verify_record(value) == value["record_sha256"]


def test_modified_payload_fails_verification():
    value = record()
    value["outcome"] = "success"
    try:
        V.verify_record(value)
    except V.VerificationError as exc:
        assert "mismatch" in str(exc)
    else:
        raise AssertionError("modified audit record unexpectedly verified")


def test_missing_or_malformed_digest_fails_closed():
    value = record()
    del value["record_sha256"]
    try:
        V.verify_record(value)
    except V.VerificationError as exc:
        assert "record_sha256" in str(exc)
    else:
        raise AssertionError("missing digest unexpectedly verified")


def test_unsupported_schema_and_non_object_fail():
    for value in ([], {"schema_version": 2, "record_sha256": "0" * 64}):
        try:
            V.verify_record(value)
        except V.VerificationError:
            pass
        else:
            raise AssertionError("invalid record unexpectedly verified")
