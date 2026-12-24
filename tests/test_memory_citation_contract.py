"""Contract and fail-closed tests for FSA memory citations."""
from __future__ import annotations

import json
from pathlib import Path

from jsonschema import Draft202012Validator, FormatChecker

ROOT = Path(__file__).resolve().parents[1]
SCHEMA_PATH = ROOT / "schema" / "memory-citation.schema.json"


def schema():
    document = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
    Draft202012Validator.check_schema(document)
    return document


def valid_record():
    return {
        "schema_version": 1,
        "citation_id": "cite-001",
        "claim_id": "claim-001",
        "created_at": "2026-11-30T12:00:00Z",
        "retrieved_at": "2026-11-30T12:00:01Z",
        "source": {
            "source_type": "repository_record",
            "source_ref": "opaque://github/pull/1230/comment/7287550387",
            "source_revision": "53d85847b31dfbad27b0aed5b0960ff80bf71aed",
            "source_timestamp": "2026-11-30T18:14:01Z",
            "scope_ref": "repo:Interested-Deving-1896/fork-sync-all",
            "access_decision_ref": "access-decision-001",
        },
        "relationship": "supports",
        "epistemic_class": "observed",
        "resolution_status": "resolved_current",
        "lineage": [],
        "limitations": ["Source record supports only the stated claim."],
    }


def errors(record):
    return list(Draft202012Validator(schema(), format_checker=FormatChecker()).iter_errors(record))


def test_valid_minimal_citation_record_is_accepted():
    assert errors(valid_record()) == []


def test_fabricated_or_missing_source_reference_is_rejected():
    record = valid_record()
    record["source"].pop("source_ref")
    assert errors(record)


def test_currently_verified_requires_verification_timestamp():
    record = valid_record()
    record["epistemic_class"] = "currently_verified"
    assert any("verified_at" in error.message for error in errors(record))


def test_unknown_resolution_state_is_rejected():
    record = valid_record()
    record["resolution_status"] = "probably_current"
    assert errors(record)


def test_copied_source_content_and_secret_fields_are_rejected():
    record = valid_record()
    record["source"]["content"] = "copied private conversation text"
    record["access_token"] = "must-not-be-stored"
    assert errors(record)


def test_conflict_and_withdrawal_are_explicit_states():
    for state in ("conflicted", "withdrawn", "access_denied", "resolved_stale"):
        record = valid_record()
        record["resolution_status"] = state
        assert errors(record) == []


def test_unsupported_relationship_is_rejected():
    record = valid_record()
    record["relationship"] = "proves"
    assert errors(record)


def test_confidence_is_optional_and_bounded():
    record = valid_record()
    assert errors(record) == []
    record["confidence"] = 1.1
    assert errors(record)
