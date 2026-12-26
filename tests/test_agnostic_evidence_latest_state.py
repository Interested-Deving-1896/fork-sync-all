import json
from pathlib import Path

import pytest
from jsonschema import Draft202012Validator, FormatChecker

ROOT = Path(__file__).resolve().parents[1]
SCHEMA = json.loads((ROOT / "schemas/agnostic-evidence-latest-state.schema.json").read_text())
FIXTURE = json.loads((ROOT / "tests/fixtures/agnostic-evidence-latest-state.json").read_text())
VALIDATOR = Draft202012Validator(SCHEMA, format_checker=FormatChecker())


def test_synthetic_latest_commit_evidence_is_valid():
    VALIDATOR.validate(FIXTURE)


@pytest.mark.parametrize("engine_id,object_type", [
    ("ALCE", "commit"),
    ("ALHE", "branch_head"),
    ("ALME", "merge_event"),
])
def test_latest_state_engines_keep_distinct_object_types(engine_id, object_type):
    record = dict(FIXTURE)
    record["engine_id"] = engine_id
    record["selected"] = dict(FIXTURE["selected"], object_type=object_type)
    if engine_id == "ALME":
        record["selected"].update({
            "provider_object_id": "synthetic-merge-7",
            "source_change_id": "PR-17",
            "target_ref": "refs/heads/main",
            "merge_state": "completed",
            "completed_at": "2026-12-25T17:59:00Z",
            "merge_method": "squash",
        })
    VALIDATOR.validate(record)


def test_aebte_requires_evidence_and_approval():
    record = {
        "schema_version": 1, "engine_id": "AEBTE", "request_id": "treatment-1",
        "provider": "synthetic", "repository": "example/repo",
        "scope": {"kind": "finding_set", "identity": "fixture-findings"},
        "observed_at": "2026-12-25T18:00:00Z", "status": "none", "complete": True,
        "selected": None, "candidate_count": 1, "selection_basis": "not_applicable",
        "freshness": {"policy": "fixture-only", "fresh": True, "max_age_seconds": 300},
        "evidence": [{"evidence_id": "ev-1", "source": "synthetic", "observed_at": "2026-12-25T18:00:00Z", "complete": True}],
        "treatment": {
            "finding_id": "finding-1", "confidence": "confirmed", "severity": "medium",
            "disposition": "propose_remediation", "recommendation": "Prepare a reviewable remediation proposal.",
            "evidence_ids": ["ev-1"], "approval_required": True,
            "verification": ["Re-collect the original evidence after an independently approved change."]
        },
        "execution_enabled": False
    }
    VALIDATOR.validate(record)
    record["treatment"]["approval_required"] = False
    assert list(VALIDATOR.iter_errors(record))


def test_latest_merge_cannot_claim_a_merge_candidate_as_a_merge_event():
    record = dict(FIXTURE)
    record["engine_id"] = "ALME"
    record["selected"] = dict(FIXTURE["selected"], object_type="commit")
    assert list(VALIDATOR.iter_errors(record))


def test_incomplete_evidence_cannot_claim_a_selected_result():
    record = dict(FIXTURE, complete=False, incomplete_reasons=["pagination incomplete"])
    assert list(VALIDATOR.iter_errors(record))


def test_execution_cannot_be_enabled():
    record = dict(FIXTURE, execution_enabled=True)
    assert list(VALIDATOR.iter_errors(record))
