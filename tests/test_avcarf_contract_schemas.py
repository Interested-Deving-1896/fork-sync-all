import copy
import json
from pathlib import Path

import jsonschema
import pytest

ROOT = Path(__file__).resolve().parents[1]
RESULT_SCHEMA = json.loads(
    (ROOT / "schemas" / "avcarf-result.schema.json").read_text(encoding="utf-8")
)
CATALOG_SCHEMA = json.loads(
    (ROOT / "schemas" / "avcarf-qualification-catalog.schema.json").read_text(encoding="utf-8")
)
CATALOG_FIXTURE = json.loads(
    (ROOT / "tests" / "fixtures" / "avcarf-qualification-catalog.json").read_text(encoding="utf-8")
)


def valid_result():
    return {
        "schema_version": 1,
        "request_digest": "sha256:" + "1" * 64,
        "verdict": "verified_candidate",
        "classification": "divergent",
        "inputs": {
            "base_commit": "a" * 40,
            "source_commit": "b" * 40,
            "target_commit": "c" * 40,
            "object_format": "sha1",
            "git_version": "2.52.0",
            "configuration_digest": "sha256:" + "2" * 64,
        },
        "merge_bases": ["d" * 40],
        "conflicts": [],
        "candidate": {"tree_id": "e" * 40, "deterministic": True},
        "verification": {
            "objects_present": True,
            "graph_complete": True,
            "refs_unchanged": True,
            "repository_unchanged": True,
            "configuration_pinned": True,
            "cleanup_complete": True,
        },
        "provenance": {
            "format": "avcarf-provenance-v1",
            "artifact_digest": "sha256:" + "3" * 64,
            "redacted": True,
        },
    }


def test_avcarf_schemas_are_valid_draft_2020_12():
    jsonschema.Draft202012Validator.check_schema(RESULT_SCHEMA)
    jsonschema.Draft202012Validator.check_schema(CATALOG_SCHEMA)


def test_specification_only_catalog_fixture_matches_schema():
    jsonschema.Draft202012Validator(CATALOG_SCHEMA).validate(CATALOG_FIXTURE)
    assert CATALOG_FIXTURE["status"] == "specification_only_not_executed"
    assert len(CATALOG_FIXTURE["fixtures"]) == 20


def test_clean_divergent_candidate_matches_result_schema():
    jsonschema.Draft202012Validator(RESULT_SCHEMA).validate(valid_result())


def test_result_rejects_mixed_object_format_in_merge_bases():
    result = valid_result()
    result["merge_bases"] = ["f" * 64]
    with pytest.raises(jsonschema.ValidationError):
        jsonschema.Draft202012Validator(RESULT_SCHEMA).validate(result)


def test_result_rejects_mixed_object_format_in_conflict_object_ids():
    result = valid_result()
    result["verdict"] = "conflicts_present"
    result["classification"] = "divergent"
    result["candidate"] = None
    result["conflicts"] = [{
        "path": "file.txt",
        "kind": "content",
        "stages": ["base", "ours", "theirs"],
        "object_ids": ["f" * 64],
    }]
    with pytest.raises(jsonschema.ValidationError):
        jsonschema.Draft202012Validator(RESULT_SCHEMA).validate(result)


def test_result_rejects_mixed_object_format_in_candidate_tree():
    result = valid_result()
    result["candidate"]["tree_id"] = "f" * 64
    with pytest.raises(jsonschema.ValidationError):
        jsonschema.Draft202012Validator(RESULT_SCHEMA).validate(result)


def test_no_op_requires_up_to_date_and_no_candidate_or_conflicts():
    result = valid_result()
    result["verdict"] = "no_op"
    result["classification"] = "divergent"
    result["candidate"] = None
    with pytest.raises(jsonschema.ValidationError):
        jsonschema.Draft202012Validator(RESULT_SCHEMA).validate(result)


def test_conflicts_present_requires_at_least_one_conflict_and_no_candidate():
    result = valid_result()
    result["verdict"] = "conflicts_present"
    result["classification"] = "divergent"
    result["candidate"] = None
    result["conflicts"] = []
    with pytest.raises(jsonschema.ValidationError):
        jsonschema.Draft202012Validator(RESULT_SCHEMA).validate(result)


def test_non_success_verdict_cannot_carry_candidate():
    result = valid_result()
    result["verdict"] = "manual_review_required"
    result["classification"] = "divergent"
    with pytest.raises(jsonschema.ValidationError):
        jsonschema.Draft202012Validator(RESULT_SCHEMA).validate(result)


def test_successful_candidate_requires_all_verification_flags_true():
    result = valid_result()
    result["verification"]["refs_unchanged"] = False
    with pytest.raises(jsonschema.ValidationError):
        jsonschema.Draft202012Validator(RESULT_SCHEMA).validate(result)


def test_qualified_catalog_requires_external_attestation_reference():
    catalog = copy.deepcopy(CATALOG_FIXTURE)
    catalog["status"] = "qualified"
    with pytest.raises(jsonschema.ValidationError):
        jsonschema.Draft202012Validator(CATALOG_SCHEMA).validate(catalog)


def test_qualified_catalog_requires_successful_attestation_assertions():
    catalog = copy.deepcopy(CATALOG_FIXTURE)
    catalog["status"] = "qualified"
    catalog["qualification_attestation"] = {
        "attestation_uri": "https://example.invalid/attestation.json",
        "attestation_digest": "sha256:" + "4" * 64,
        "signer_identity": "test-signer",
        "verified_at": "2026-12-29T12:00:00Z",
        "fixture_suite_digest": "sha256:" + "5" * 64,
        "environment_image_digest": "sha256:" + "6" * 64,
        "independent_review_uri": "https://example.invalid/review",
        "all_fixtures_passed": False,
        "protected_refs_unchanged": True,
    }
    with pytest.raises(jsonschema.ValidationError):
        jsonschema.Draft202012Validator(
            CATALOG_SCHEMA, format_checker=jsonschema.FormatChecker()
        ).validate(catalog)
