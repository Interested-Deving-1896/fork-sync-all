from __future__ import annotations

import importlib.util
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("org_group_mapping_contract", ROOT / "scripts" / "org_group_mapping_contract.py")
MODULE = importlib.util.module_from_spec(SPEC)
assert SPEC and SPEC.loader
sys.modules[SPEC.name] = MODULE
SPEC.loader.exec_module(MODULE)


def document():
    return {
        "schema_version": 1,
        "mapping_revision": "mapping-rev-1",
        "mappings": [{
            "mapping_id": "openos-project",
            "status": "active",
            "authority": "joint",
            "github_org": {"instance": "https://github.com", "id": 10001, "node_id": "O_synthetic_10001", "login": "openos-project"},
            "gitlab_group": {"instance": "https://gitlab.com", "id": 20001, "full_path": "openos-project", "parent_id": None},
            "provenance": {"source": "offline-fixture", "reference": "fixture:org-group-1", "recorded_at": "2026-12-08T00:00:00Z"},
            "loop_prevention": {"origin_operation_id": "fixture-operation-1", "last_reconciled_revision": "mapping-rev-1"},
        }],
        "observations": {
            "observed_at": "2026-12-09T06:55:00Z",
            "freshness_policy": {"evaluation_time": "2026-12-09T07:00:00Z", "max_age_seconds": 3600},
            "incomplete_reasons": [],
            "github": {"instance": "https://github.com", "complete": True, "organizations": [
                {"id": 10001, "node_id": "O_synthetic_10001", "login": "openos-project", "archived": False, "accessible": True}
            ]},
            "gitlab": {"instance": "https://gitlab.com", "complete": True, "groups": [
                {"id": 20001, "full_path": "openos-project", "parent_id": None, "archived": False, "marked_for_deletion": False, "accessible": True}
            ]},
        },
    }


def test_valid_explicit_mapping_is_verified_in_both_directions():
    data = document()
    forward = MODULE.assess(data, "github_to_gitlab")
    reverse = MODULE.assess(data, "gitlab_to_github")
    assert forward["status"] == reverse["status"] == "unverified"
    assert forward["results"][0]["status"] == "matched_unverified"
    assert reverse["results"][0]["status"] == "matched_unverified"
    assert forward["results"][0]["source_identity"] == data["mappings"][0]["github_org"]
    assert reverse["results"][0]["source_identity"] == data["mappings"][0]["gitlab_group"]
    assert forward["provider_requests"] == forward["provider_mutations"] == 0


def test_mismatched_github_node_id_is_not_treated_as_same_identity():
    data = document()
    data["observations"]["github"]["organizations"][0]["node_id"] = "O_different"
    result = MODULE.assess(data, "github_to_gitlab")
    assert result["results"][0]["status"] == "identity_mismatch"
    assert result["status"] == "blocked"


def test_matching_names_without_matching_immutable_ids_never_adopts():
    data = document()
    data["observations"]["gitlab"]["groups"][0]["id"] = 999
    result = MODULE.assess(data, "github_to_gitlab")
    assert result["results"][0]["status"] == "group_not_observed"
    assert result["results"][0]["action"] == "none"


def test_renamed_login_and_path_are_metadata_drift_not_new_identity():
    data = document()
    data["observations"]["github"]["organizations"][0]["login"] = "renamed-org"
    data["observations"]["gitlab"]["groups"][0]["full_path"] = "renamed-group"
    result = MODULE.assess(data, "gitlab_to_github")
    assert result["results"][0]["status"] == "metadata_drift"
    assert "immutable IDs still match" in result["results"][0]["reasons"][0]


def test_subgroup_is_never_accepted_as_an_organization_mapping():
    data = document()
    data["observations"]["gitlab"]["groups"][0]["parent_id"] = 20001
    result = MODULE.assess(data, "github_to_gitlab")
    assert result["results"][0]["status"] == "wrong_resource_type"


def test_incomplete_pagination_blocks_assessment():
    data = document()
    data["observations"]["gitlab"]["complete"] = False
    result = MODULE.assess(data, "github_to_gitlab")
    assert result["status"] == "incomplete"
    assert result["results"][0]["status"] == "incomplete"


def test_duplicate_mapping_of_same_organization_or_group_is_rejected():
    data = document()
    duplicate = dict(data["mappings"][0])
    duplicate["mapping_id"] = "second-map"
    data["mappings"].append(duplicate)
    errors = MODULE.validate_document(data)
    assert any("organization identity is mapped more than once" in e for e in errors)
    assert any("group identity is mapped more than once" in e for e in errors)


def test_duplicate_origin_operation_id_is_rejected_to_prevent_loops():
    data = document()
    duplicate = dict(data["mappings"][0])
    duplicate["mapping_id"] = "second-map"
    duplicate["github_org"] = {"instance": "https://github.com", "id": 10002, "login": "other"}
    duplicate["gitlab_group"] = {"instance": "https://gitlab.com", "id": 20002, "full_path": "other", "parent_id": None}
    data["mappings"].append(duplicate)
    errors = MODULE.validate_document(data)
    assert any("duplicate origin_operation_id" in e for e in errors)


def test_archived_or_deletion_pending_resource_is_blocked():
    data = document()
    data["observations"]["gitlab"]["groups"][0]["marked_for_deletion"] = True
    result = MODULE.assess(data, "github_to_gitlab")
    assert result["results"][0]["status"] == "resource_unavailable"


def test_unknown_mapping_direction_is_rejected():
    data = document()
    try:
        MODULE.assess(data, "bidirectional")
    except MODULE.ContractError:
        pass
    else:
        raise AssertionError("unsupported direction must be rejected")


def test_boolean_ids_are_not_accepted_as_integer_provider_ids():
    data = document()
    data["mappings"][0]["github_org"]["id"] = True
    assert any("github_org.id must be a positive integer" in e for e in MODULE.validate_document(data))


def test_empty_or_missing_provenance_fails_closed():
    data = document()
    data["mappings"][0]["provenance"]["reference"] = ""
    assert any("provenance.reference is required" in e for e in MODULE.validate_document(data))


def test_retired_mapping_is_not_reactivated_by_observation():
    data = document()
    data["mappings"][0]["status"] = "retired"
    result = MODULE.assess(data, "github_to_gitlab")
    assert result["results"][0]["status"] == "retired"


def test_assessment_is_deterministic_and_contains_no_write_controls():
    data = document()
    first = MODULE.assess(data, "github_to_gitlab")
    second = MODULE.assess(data, "github_to_gitlab")
    assert first == second
    assert first["read_only"] is True
    assert first["workflow_dispatch"] is False
    assert first["mirror_propagation"] is False



def test_stale_observation_fails_closed():
    data = document()
    data["observations"]["freshness_policy"]["max_age_seconds"] = 1
    result = MODULE.assess(data, "github_to_gitlab")
    assert result["status"] == "incomplete"
    assert any("maximum age" in reason for reason in result["results"][0]["reasons"])


def test_timezone_naive_timestamp_is_rejected():
    data = document()
    data["observations"]["observed_at"] = "2026-12-09T06:55:00"
    assert any("timezone-aware ISO-8601" in error for error in MODULE.validate_document(data))


def test_inaccessible_individual_resource_is_distinguished():
    data = document()
    data["observations"]["gitlab"]["groups"][0]["accessible"] = False
    result = MODULE.assess(data, "github_to_gitlab")
    assert result["results"][0]["status"] == "resource_inaccessible"
    assert result["status"] == "blocked"


def test_unhashable_enum_values_return_validation_errors_not_type_errors():
    data = document()
    data["mappings"][0]["status"] = []
    data["mappings"][0]["authority"] = {}
    errors = MODULE.validate_document(data)
    assert any("status is invalid" in error for error in errors)
    assert any("authority is invalid" in error for error in errors)
