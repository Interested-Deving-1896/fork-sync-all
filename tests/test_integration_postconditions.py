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


def sequence_plan_for(revisions):
    unsigned = {
        "schema_version": "1.0",
        "policy_revision": "policy:fixture-v1",
        "status": "ready_to_validate",
        "waves": [sorted(revisions)],
        "components": [
            {"id": cid, "revision": revision, "dependencies": [], "contract_versions": {},
             "readiness": "ready", "readiness_evidence_refs": [f"evidence:{cid}"], "wave": 0}
            for cid, revision in sorted(revisions.items())
        ],
        "blockers": [],
        "lifecycle_gates": {
            "source_integration": "not_started", "runtime_deployment": "not_started",
            "workflow_activation": "not_started", "writer_activation": "not_started",
            "downstream_propagation": "not_started"
        },
        "execution": "not_performed",
        "authorization": "not_requested",
    }
    unsigned["plan_digest"] = hashlib.sha256(
        json.dumps(unsigned, sort_keys=True, separators=(",", ":"), ensure_ascii=False,
                   allow_nan=False).encode("utf-8")
    ).hexdigest()
    return unsigned


def test_composes_exact_revision_bound_1049_sequence_plan():
    data = record()
    data["sequence_plan"] = sequence_plan_for(data["plan"]["component_revisions"])
    assert ip.validate_envelope(data) == []
    assert ip.evaluate(data, now=NOW)["outcome"] == "verified"


def test_sequence_plan_revision_mismatch_is_rejected():
    data = record()
    data["sequence_plan"] = sequence_plan_for(data["plan"]["component_revisions"])
    data["sequence_plan"]["components"][0]["revision"] = "f" * 40
    assert any("do not exactly match" in item for item in ip.validate_envelope(data))


def test_sequence_plan_digest_tampering_is_rejected():
    data = record()
    data["sequence_plan"] = sequence_plan_for(data["plan"]["component_revisions"])
    data["sequence_plan"]["waves"] = []
    assert any("plan_digest does not match" in item for item in ip.validate_envelope(data))


def test_blocked_or_authorized_sequence_plan_is_not_accepted_as_readiness_input():
    data = record()
    data["sequence_plan"] = sequence_plan_for(data["plan"]["component_revisions"])
    data["sequence_plan"]["status"] = "blocked"
    assert any("ready_to_validate" in item for item in ip.validate_envelope(data))


def test_sequence_plan_with_blockers_is_rejected_even_if_status_claims_ready():
    data = record()
    data["sequence_plan"] = sequence_plan_for(data["plan"]["component_revisions"])
    data["sequence_plan"]["blockers"] = ["component: blocked"]
    assert any("empty blockers array" in item for item in ip.validate_envelope(data))


def test_sequence_plan_requires_ready_components_and_evidence_refs():
    data = record()
    data["sequence_plan"] = sequence_plan_for(data["plan"]["component_revisions"])
    data["sequence_plan"]["components"][0]["readiness"] = "unknown"
    assert any("is not ready" in item for item in ip.validate_envelope(data))


def _redigest_sequence_plan(plan):
    unsigned = dict(plan)
    unsigned.pop("plan_digest", None)
    plan["plan_digest"] = hashlib.sha256(
        json.dumps(unsigned, sort_keys=True, separators=(",", ":"), ensure_ascii=False,
                   allow_nan=False).encode("utf-8")
    ).hexdigest()


def test_sequence_plan_requires_all_lifecycle_gates_to_remain_not_started():
    data = record()
    data["sequence_plan"] = sequence_plan_for(data["plan"]["component_revisions"])
    data["sequence_plan"]["lifecycle_gates"]["workflow_activation"] = "activated"
    _redigest_sequence_plan(data["sequence_plan"])
    assert any("lifecycle_gates" in item for item in ip.validate_envelope(data))


def test_sequence_plan_requires_wave_membership_to_match_component_wave_indexes():
    data = record()
    data["sequence_plan"] = sequence_plan_for(data["plan"]["component_revisions"])
    data["sequence_plan"]["waves"] = [data["sequence_plan"]["waves"][0][:-1]]
    _redigest_sequence_plan(data["sequence_plan"])
    assert any("waves must contain every component exactly once" in item
               for item in ip.validate_envelope(data))


def test_sequence_plan_rejects_dependency_in_same_or_later_wave():
    data = record()
    data["sequence_plan"] = sequence_plan_for(data["plan"]["component_revisions"])
    components = data["sequence_plan"]["components"]
    components[1]["dependencies"] = [components[0]["id"]]
    components[1]["wave"] = 0
    _redigest_sequence_plan(data["sequence_plan"])
    assert any("not in an earlier wave" in item for item in ip.validate_envelope(data))


def test_actual_1049_build_plan_output_is_consumed_by_1557_adapter():
    """Exercise the real #1049 planner, not a hand-built contract-shaped fixture."""
    planner_path = ROOT / "scripts" / "integration_sequence.py"
    planner_spec = importlib.util.spec_from_file_location("integration_sequence", planner_path)
    planner = importlib.util.module_from_spec(planner_spec)
    planner_spec.loader.exec_module(planner)

    data = record()
    revisions = data["plan"]["component_revisions"]
    sequence_input = {
        "schema_version": "1.0",
        "policy_revision": "policy:runtime-composition-test-v1",
        "components": [
            {"id": "fsa", "revision": revisions["fsa"], "dependencies": [],
             "contract_versions": {}, "requires_contracts": {},
             "readiness": {"state": "ready", "source_revision": revisions["fsa"],
                           "evidence_refs": ["fixture:evidence:fsa"]}},
            {"id": "adapter", "revision": revisions["adapter"], "dependencies": ["fsa"],
             "contract_versions": {}, "requires_contracts": {},
             "readiness": {"state": "ready", "source_revision": revisions["adapter"],
                           "evidence_refs": ["fixture:evidence:adapter"]}},
        ],
    }
    sequence_plan = planner.build_plan(sequence_input)
    assert sequence_plan["status"] == "ready_to_validate"
    assert sequence_plan["waves"] == [["fsa"], ["adapter"]]
    assert planner.validate_plan_identity(sequence_plan)

    data["sequence_plan"] = sequence_plan
    assert ip.validate_envelope(data) == []
    assert ip.evaluate(data, now=NOW)["outcome"] == "verified"

    tampered = copy.deepcopy(data)
    tampered["sequence_plan"]["components"][1]["revision"] = "f" * 40
    assert ip.evaluate(tampered, now=NOW)["outcome"] == "unverifiable"
