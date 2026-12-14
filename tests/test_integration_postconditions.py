import copy
import importlib.util
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MODULE = ROOT / "scripts" / "integration_postconditions.py"
spec = importlib.util.spec_from_file_location("integration_postconditions", MODULE)
ip = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ip)

NOW = datetime(2026, 12, 13, 12, 0, tzinfo=timezone.utc)


def record():
    plan = {
        "provider": "github",
        "instance": "github.com",
        "target_id": "repo:Interested-Deving-1896/fork-sync-all",
        "operation_id": "fsa-op-integration-test-0001",
        "plan_digest": "a" * 64,
        "component_revisions": {"fsa": "1" * 40, "adapter": "2" * 40},
        "execution_status": "completed",
    }
    target = json.dumps(
        {"provider": plan["provider"], "instance": plan["instance"], "target_id": plan["target_id"]},
        sort_keys=True, separators=(",", ":"),
    )
    revision = hashlib.sha256(json.dumps(
        plan["component_revisions"], sort_keys=True, separators=(",", ":")
    ).encode()).hexdigest()
    operation = {
        "schema_version": "1.0",
        "operation_id": plan["operation_id"],
        "operation_type": "integration_postcondition_verification",
        "target": target,
        "revision": revision,
        "acceptance_criteria": ["workflow-binding-present"],
        "policy": {"required_evidence": []},
    }
    preflight_evidence = [{
        "evidence_id": "preflight-evidence",
        "kind": "integration-plan",
        "status": "observed",
        "source": "offline-fixture",
        "revision": revision,
        "locator": "plan:" + plan["plan_digest"],
    }]
    preflight = ip.operation_lifecycle.evaluate_preflight(operation, preflight_evidence)
    observation = {
        "postcondition_id": "workflow-binding-present",
        "provider": plan["provider"],
        "instance": plan["instance"],
        "target_id": plan["target_id"],
        "operation_id": plan["operation_id"],
        "plan_digest": plan["plan_digest"],
        "component_revisions": copy.deepcopy(plan["component_revisions"]),
        "observed_state": "present",
        "observed_at": "2026-12-13T11:45:00Z",
        "coverage_complete": True,
        "pagination_complete": True,
        "collector_id": "github-readonly-observer",
        "collector_version": "1.2.0",
        "collector_read_only": True,
        "collector_independent": True,
        "evidence_id": "evidence:integration:1",
        "evidence_digest": "b" * 64,
    }
    return {
        "schema_version": "1.0",
        "plan": plan,
        "preflight": preflight,
        "required_postconditions": [{"id": "workflow-binding-present", "expected_state": "present"}],
        "observations": [observation],
    }


def test_exact_fresh_independent_observation_delegates_to_canonical_postflight():
    result = ip.evaluate(record(), now=NOW)
    assert result["outcome"] == "verified"
    assert result["verified_count"] == 1
    assert result["canonical_postflight"]["status"] == "passed"


def test_wrong_target_is_ambiguous():
    data = record()
    data["observations"][0]["target_id"] = "repo:wrong/target"
    assert ip.evaluate(data, now=NOW)["outcome"] == "ambiguous"


def test_wrong_component_revision_is_ambiguous():
    data = record()
    data["observations"][0]["component_revisions"]["fsa"] = "3" * 40
    assert ip.evaluate(data, now=NOW)["outcome"] == "ambiguous"


def test_stale_observation_is_not_verified():
    data = record()
    data["observations"][0]["observed_at"] = "2026-12-12T00:00:00Z"
    assert ip.evaluate(data, now=NOW, max_age_seconds=3600)["outcome"] == "stale"


def test_incomplete_pagination_is_partial():
    data = record()
    data["observations"][0]["pagination_complete"] = False
    assert ip.evaluate(data, now=NOW)["outcome"] == "partial"


def test_writer_reported_state_is_not_independent_verification():
    data = record()
    data["observations"][0]["collector_independent"] = False
    assert ip.evaluate(data, now=NOW)["outcome"] == "unverifiable"


def test_missing_evidence_digest_is_unverifiable():
    data = record()
    data["observations"][0]["evidence_digest"] = "not-a-digest"
    assert ip.evaluate(data, now=NOW)["outcome"] == "unverifiable"


def test_missing_required_observation_is_unverifiable():
    data = record()
    data["observations"] = []
    assert ip.evaluate(data, now=NOW)["outcome"] == "unverifiable"


def test_mismatched_observed_state_fails_through_canonical_postflight():
    data = record()
    data["observations"][0]["observed_state"] = "absent"
    result = ip.evaluate(data, now=NOW)
    assert result["outcome"] == "failed"
    assert result["canonical_postflight"]["status"] == "failed"


def test_duplicate_observations_are_ambiguous():
    data = record()
    data["observations"].append(dict(data["observations"][0]))
    assert ip.evaluate(data, now=NOW)["outcome"] == "ambiguous"


def test_unrecognized_schema_fails_closed():
    data = record()
    data["schema_version"] = "future"
    assert ip.evaluate(data, now=NOW)["outcome"] == "unverifiable"


def test_future_timestamp_is_ambiguous():
    data = record()
    data["observations"][0]["observed_at"] = "2026-12-13T13:00:00Z"
    assert ip.evaluate(data, now=NOW)["outcome"] == "ambiguous"


def test_inaccessible_provider_state_is_preserved():
    data = record()
    data["observations"][0]["collection_status"] = "inaccessible"
    assert ip.evaluate(data, now=NOW)["outcome"] == "inaccessible"


def test_unsupported_provider_state_is_preserved():
    data = record()
    data["observations"][0]["collection_status"] = "unsupported"
    assert ip.evaluate(data, now=NOW)["outcome"] == "unsupported"


def test_not_applicable_requires_versioned_owned_rule():
    data = record()
    data["required_postconditions"][0]["applicability"] = {
        "status": "not_applicable", "rule_id": "rule:optional-binding",
        "rule_version": "1.0", "owner": "integration-contract-owner",
        "rationale": "This provider has no workflow binding concept for this target class.",
    }
    data["observations"] = []
    assert ip.evaluate(data, now=NOW)["outcome"] == "not_applicable"


def test_invalid_preflight_cannot_be_promoted_to_verified():
    data = record()
    data["preflight"]["status"] = "blocked"
    assert ip.evaluate(data, now=NOW)["outcome"] == "unverifiable"


def test_execution_ambiguity_survives_successful_readback():
    data = record()
    data["plan"]["execution_status"] = "ambiguous"
    result = ip.evaluate(data, now=NOW)
    assert result["outcome"] == "ambiguous"
    assert result["results"][0]["outcome"] == "verified"


def test_not_applicable_without_complete_rule_is_unverifiable():
    data = record()
    data["required_postconditions"][0]["applicability"] = {
        "status": "not_applicable", "rule_id": "rule:optional-binding",
    }
    assert ip.evaluate(data, now=NOW)["outcome"] == "unverifiable"
