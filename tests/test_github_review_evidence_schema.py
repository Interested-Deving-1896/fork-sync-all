import copy
import json
from pathlib import Path

import jsonschema
import pytest

ROOT = Path(__file__).resolve().parents[1]
SCHEMA = json.loads((ROOT / "schemas" / "github-review-evidence.schema.json").read_text(encoding="utf-8"))
VALID = {
    "schema_version": 1,
    "provider": "github",
    "repository": "example/repo",
    "pull_request_number": 7,
    "base_sha": "a" * 40,
    "head_sha": "b" * 40,
    "author": {"account_id": 1, "login": "author", "account_type": "User",
               "account_identity_verified": True, "natural_person_verified": False},
    "contributors": [{"account_id": 2, "login": "contributor", "account_type": "User",
                      "account_identity_verified": True, "natural_person_verified": False}],
    "changed_files": ["README.md"],
    "reviews": [{"review_id": 10,
                 "reviewer": {"account_id": 3, "login": "reviewer", "account_type": "User",
                              "account_identity_verified": True, "natural_person_verified": False},
                 "state": "APPROVED", "commit_sha": "b" * 40,
                 "submitted_at": "2026-12-21T00:00:00Z", "dismissed": False,
                 "provider": "github", "source_url": "https://github.com/example/repo/pull/7"}],
    "check_runs": [{"check_run_id": 22, "name": "tests", "status": "completed",
                    "conclusion": "success", "head_sha": "b" * 40,
                    "provider": "github", "source_url": "https://github.com/example/repo/actions/runs/22"}],
    "required_checks_policy": "unknown",
    "branch_protection_evidence_collected": False,
    "natural_person_identity_verified": False,
    "provider_evidence_verified_by_engine": True,
    "evidence_scope": "github_api_read_only_records",
    "limitations": ["GitHub account identity does not prove a natural person's identity."],
    "execution_enabled": False,
    "authorization_granted": False,
    "side_effects": "GET_only"
}


def test_provider_evidence_schema_is_valid_draft_2020_12():
    jsonschema.Draft202012Validator.check_schema(SCHEMA)


def test_valid_provider_evidence_packet_matches_schema():
    jsonschema.Draft202012Validator(SCHEMA).validate(VALID)


@pytest.mark.parametrize(("field", "value"), [
    ("natural_person_identity_verified", True),
    ("required_checks_policy", "all_checks_required"),
    ("branch_protection_evidence_collected", True),
    ("execution_enabled", True),
    ("authorization_granted", True),
    ("side_effects", "write"),
])
def test_schema_rejects_claims_outside_collector_authority(field, value):
    packet = copy.deepcopy(VALID)
    packet[field] = value
    with pytest.raises(jsonschema.ValidationError):
        jsonschema.Draft202012Validator(SCHEMA).validate(packet)


def test_schema_rejects_unknown_fields():
    packet = copy.deepcopy(VALID)
    packet["human_approval"] = True
    with pytest.raises(jsonschema.ValidationError):
        jsonschema.Draft202012Validator(SCHEMA).validate(packet)


def test_schema_rejects_invalid_revision_sha():
    packet = copy.deepcopy(VALID)
    packet["head_sha"] = "latest"
    with pytest.raises(jsonschema.ValidationError):
        jsonschema.Draft202012Validator(SCHEMA).validate(packet)
