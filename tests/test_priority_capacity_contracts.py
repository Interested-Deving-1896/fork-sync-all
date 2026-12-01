import importlib.util
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts/priority-capacity-contracts.py"
spec = importlib.util.spec_from_file_location("priority_capacity_contracts", SCRIPT)
contracts = importlib.util.module_from_spec(spec)
spec.loader.exec_module(contracts)


def request(**overrides):
    value = {
        "contract_version": 1,
        "work_id": "offline-test/1",
        "priority": 2,
        "priority_source": "engine-contract",
        "resources": {"runner_slots": 1, "api_quota_calls": 0},
        "trust_class": "constrained",
        "side_effect_mode": "read-only",
        "retry": {"idempotent": True, "max_attempts": 2},
    }
    value.update(overrides)
    return value


def observation(**overrides):
    value = {
        "platform": "github",
        "scope": "fixture/repository",
        "source": "offline-fixture",
        "observed_at": datetime.now(timezone.utc).isoformat(),
        "confidence": "high",
        "coverage": ["runner_slots"],
        "dimensions": {"runner_slots": {"total": 20, "running": 10, "queued": 0}},
    }
    value.update(overrides)
    return value


def test_workflow_classifier_default_and_dispatch_default_are_distinct():
    tiers = yaml.safe_load((ROOT / "config/workflow-priority-tiers.yml").read_text())
    cfg = yaml.safe_load((ROOT / "config/priority-capacity-contracts.yml").read_text())
    assert contracts.resolve_workflow_tier("not-listed", tiers)["tier"] == 3
    assert contracts.resolve_dispatch_priority(None, cfg)["priority"] == 2


def test_named_workflow_tier_and_explicit_dispatch_priority():
    tiers = yaml.safe_load((ROOT / "config/workflow-priority-tiers.yml").read_text())
    cfg = yaml.safe_load((ROOT / "config/priority-capacity-contracts.yml").read_text())
    assert contracts.resolve_workflow_tier("PR Gate", tiers)["tier"] == 1
    assert contracts.resolve_dispatch_priority(4, cfg)["priority"] == 4


def test_duplicate_workflow_declarations_are_rejected():
    with pytest.raises(contracts.ContractError, match="duplicate"):
        contracts.resolve_workflow_tier("same", {"tiers": [{"name": "same", "tier": 2}, {"name": "same", "tier": 3}]})


@pytest.mark.parametrize("bad", [0, 5, True, "1"])
def test_invalid_priority_is_rejected(bad):
    with pytest.raises(contracts.ContractError):
        contracts.resolve_dispatch_priority(bad, {"dispatch_admission": {"default_priority": 2}})


def test_resource_contract_requires_explicit_retry_and_resource_units():
    with pytest.raises(contracts.ContractError, match="runner_slots"):
        contracts.validate_resource_request(request(resources={}))
    with pytest.raises(contracts.ContractError, match="idempotent"):
        contracts.validate_resource_request(request(retry={"max_attempts": 2}))


def test_fresh_capacity_requires_authorization_before_admit():
    result = contracts.simulate_admission(request(), observation())
    assert result["decision"] == "require-review"
    assert result["reason_code"] == "authorization-not-evaluated"
    assert result["runner_placement_proposal"]["mutation_performed"] is False


def test_authorized_fresh_capacity_produces_proposal_only():
    result = contracts.simulate_admission(request(), observation(), authorization="authorized")
    assert result["decision"] == "admit"
    assert result["runner_placement_proposal"]["status"] == "proposal-only"
    assert result["provider_mutations"] is False


def test_unknown_capacity_never_auto_admits_even_critical_priority():
    unknown = observation(confidence="unknown", dimensions={"runner_slots": {"total": None, "running": 0, "queued": 0}})
    result = contracts.simulate_admission(request(priority=1), unknown, authorization="authorized")
    assert result["decision"] == "require-review"
    assert result["reason_code"] == "capacity-unknown"


def test_stale_capacity_never_auto_admits_even_critical_priority():
    stale = observation(observed_at=(datetime.now(timezone.utc) - timedelta(hours=2)).isoformat())
    result = contracts.simulate_admission(request(priority=1), stale, authorization="authorized")
    assert result["decision"] == "require-review"
    assert result["reason_code"] == "capacity-stale"


def test_low_confidence_and_uncovered_resource_do_not_increase_admission():
    low = observation(confidence="low")
    assert contracts.simulate_admission(request(), low, authorization="authorized")["decision"] == "defer"
    extra = observation(dimensions={"runner_slots": {"total": 20, "running": 1, "queued": 0}, "gpu": {"total": 8}})
    assert contracts.simulate_admission(request(), extra, authorization="authorized")["reason_code"] == "unsupported-resource-dimension"


def test_api_quota_is_not_collapsed_into_runner_slots():
    req = request(resources={"runner_slots": 1, "api_quota_calls": 25})
    result = contracts.simulate_admission(req, observation(), authorization="authorized")
    assert result["decision"] == "defer"
    assert result["reason_code"] == "api-quota-evidence-required"
    assert result["api_quota"]["authority"] == "quota-reserve"


def test_denied_authorization_overrides_high_priority_and_capacity():
    result = contracts.simulate_admission(request(priority=1), observation(), authorization="denied")
    assert result["decision"] == "reject"
    assert result["reason_code"] == "authorization-denied"
    assert result["authorization"]["priority_grants_authority"] is False

def test_runner_capacity_must_be_in_declared_coverage():
    incomplete = observation(coverage=[])
    with pytest.raises(contracts.ContractError, match="coverage"):
        contracts.simulate_admission(request(), incomplete)


def test_contract_schemas_are_valid_json_and_versioned():
    import json
    for path in (
        "priority-tier-contract.schema.json",
        "resource-request.schema.json",
        "capacity-observation.schema.json",
        "admission-decision.schema.json",
    ):
        schema = json.loads((ROOT / "schema" / path).read_text(encoding="utf-8"))
        assert schema["$schema"].endswith("2020-12/schema")
        assert schema["properties"]["contract_version"]["const"] == 1
