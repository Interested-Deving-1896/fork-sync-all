#!/usr/bin/env python3
"""Validate FSA priority/resource contracts and simulate admission without mutations.

This layer validates declarations and emits evidence. Existing queue, quota,
runner, dispatch, capacity, and authorization components retain their ownership.
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping

import yaml

ROOT = Path(__file__).resolve().parents[1]
CONTRACT_CONFIG = ROOT / "config/priority-capacity-contracts.yml"
TIER_CONFIG = ROOT / "config/workflow-priority-tiers.yml"
CAPACITY_CONFIG = ROOT / "config/forge-capacity.yml"
CAPACITY_SCRIPT = ROOT / "scripts/forge-capacity-manager.py"
CONFIDENCE = {"unknown": 0, "low": 1, "medium": 2, "high": 3}
VALID_ASSIGNMENT_SOURCES = {"workflow-declaration", "engine-contract", "operator-policy", "approved-override"}
VALID_TRUST = {"untrusted", "constrained", "trusted"}
VALID_SIDE_EFFECTS = {"read-only", "local-write", "provider-mutation"}
VALID_AUTH = {"not-evaluated", "authorized", "denied"}


class ContractError(ValueError):
    """A priority or capacity contract is malformed or incomplete."""


def read_yaml(path: Path) -> dict[str, Any]:
    try:
        value = yaml.safe_load(path.read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError) as exc:
        raise ContractError(f"cannot load {path}: {exc}") from exc
    if not isinstance(value, dict):
        raise ContractError(f"{path} must contain a mapping")
    return value


def load_capacity_module():
    spec = importlib.util.spec_from_file_location("fsa_forge_capacity_manager", CAPACITY_SCRIPT)
    if spec is None or spec.loader is None:
        raise ContractError("cannot load existing Forge Capacity Governor")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def resolve_workflow_tier(workflow_name: str, tier_config: Mapping[str, Any]) -> dict[str, Any]:
    if not workflow_name.strip():
        raise ContractError("workflow_name must not be empty")
    entries = tier_config.get("tiers")
    if not isinstance(entries, list):
        raise ContractError("workflow tier config must contain a tiers list")
    mapping: dict[str, int] = {}
    for entry in entries:
        if not isinstance(entry, dict) or not isinstance(entry.get("name"), str):
            raise ContractError("each workflow tier entry requires a name")
        tier = entry.get("tier")
        if isinstance(tier, bool) or tier not in (1, 2, 3, 4):
            raise ContractError(f"invalid tier for workflow {entry['name']!r}")
        if entry["name"] in mapping:
            raise ContractError(f"duplicate workflow tier declaration: {entry['name']}")
        mapping[entry["name"]] = tier
    default = tier_config.get("default_tier", 3)
    if isinstance(default, bool) or default not in (1, 2, 3, 4):
        raise ContractError("default_tier must be an integer from 1 to 4")
    found = workflow_name in mapping
    return {
        "tier": mapping.get(workflow_name, default),
        "assignment_source": "workflow-declaration" if found else "workflow-classifier-default",
        "matched": found,
        "workflow_name": workflow_name,
    }


def resolve_dispatch_priority(value: Any, contract_config: Mapping[str, Any]) -> dict[str, Any]:
    default = contract_config.get("dispatch_admission", {}).get("default_priority", 2)
    selected = default if value is None else value
    if isinstance(selected, bool) or selected not in (1, 2, 3, 4):
        raise ContractError("dispatch priority must be an integer from 1 to 4")
    return {
        "priority": selected,
        "assignment_source": "dispatch-default" if value is None else "explicit-dispatch-input",
        "default": default,
    }


def validate_resource_request(request: Mapping[str, Any]) -> dict[str, Any]:
    required = ("contract_version", "work_id", "priority", "priority_source", "resources", "trust_class", "side_effect_mode", "retry")
    missing = [key for key in required if key not in request]
    if missing:
        raise ContractError("resource request missing: " + ", ".join(missing))
    if request["contract_version"] != 1:
        raise ContractError("unsupported resource request contract_version")
    if not isinstance(request["work_id"], str) or not request["work_id"].strip():
        raise ContractError("work_id must be a non-empty string")
    if isinstance(request["priority"], bool) or request["priority"] not in (1, 2, 3, 4):
        raise ContractError("priority must be an integer from 1 to 4")
    if request["priority_source"] not in VALID_ASSIGNMENT_SOURCES:
        raise ContractError("priority_source is not an approved assignment source")
    if request["trust_class"] not in VALID_TRUST:
        raise ContractError("trust_class is invalid")
    if request["side_effect_mode"] not in VALID_SIDE_EFFECTS:
        raise ContractError("side_effect_mode is invalid")
    resources = request["resources"]
    if not isinstance(resources, dict):
        raise ContractError("resources must be an object")
    slots = resources.get("runner_slots")
    if isinstance(slots, bool) or not isinstance(slots, int) or slots < 1:
        raise ContractError("resources.runner_slots must be a positive integer")
    quota = resources.get("api_quota_calls")
    if quota is not None and (isinstance(quota, bool) or not isinstance(quota, int) or quota < 0):
        raise ContractError("resources.api_quota_calls must be a non-negative integer when supplied")
    retry = request["retry"]
    if not isinstance(retry, dict) or not isinstance(retry.get("idempotent"), bool):
        raise ContractError("retry.idempotent must be explicitly true or false")
    if "max_attempts" not in retry or isinstance(retry["max_attempts"], bool) or not isinstance(retry["max_attempts"], int) or retry["max_attempts"] < 1:
        raise ContractError("retry.max_attempts must be a positive integer")
    return {"valid": True, "runner_slots": slots, "api_quota_calls": quota}


def _reason_for_capacity(capacity: Mapping[str, Any], min_confidence: str) -> str | None:
    if capacity.get("total") is None:
        return "capacity-unknown"
    if not capacity.get("fresh"):
        return "capacity-stale"
    confidence = capacity.get("confidence", "unknown")
    if CONFIDENCE.get(confidence, 0) < CONFIDENCE[min_confidence]:
        return "capacity-confidence-insufficient"
    return None


def simulate_admission(
    request: Mapping[str, Any],
    observation: Mapping[str, Any],
    authorization: str = "not-evaluated",
    *,
    now: datetime | None = None,
) -> dict[str, Any]:
    """Pure, offline simulation; authorization is fixture input, never inferred."""
    validated = validate_resource_request(request)
    if authorization not in VALID_AUTH:
        raise ContractError("authorization must be not-evaluated, authorized, or denied")
    contract_cfg = read_yaml(CONTRACT_CONFIG)
    capacity_cfg = read_yaml(CAPACITY_CONFIG)
    capacity_module = load_capacity_module()
    now = now or datetime.now(timezone.utc)

    if not isinstance(observation, Mapping):
        raise ContractError("capacity observation must be an object")
    platform = observation.get("platform")
    scope = observation.get("scope")
    source = observation.get("source")
    observed_at = observation.get("observed_at")
    confidence = observation.get("confidence", "unknown")
    coverage = observation.get("coverage", [])
    dimensions = observation.get("dimensions", {})
    if not isinstance(scope, str) or not scope.strip() or not isinstance(source, str) or not source.strip():
        raise ContractError("capacity observation requires non-empty scope and source")
    if not isinstance(observed_at, str) or not observed_at.strip():
        raise ContractError("capacity observation requires observed_at")
    if confidence not in CONFIDENCE or not isinstance(coverage, list) or not isinstance(dimensions, dict):
        raise ContractError("capacity observation has invalid confidence, coverage, or dimensions")
    runner = dimensions.get("runner_slots", {})
    if not isinstance(runner, dict):
        raise ContractError("dimensions.runner_slots must be an object")
    for key in ("total", "running", "queued"):
        value = runner.get(key)
        if value is not None and (isinstance(value, bool) or not isinstance(value, int) or value < 0):
            raise ContractError(f"runner_slots.{key} must be a non-negative integer or null")
    if "runner_slots" not in coverage:
        raise ContractError("capacity observation coverage must explicitly include runner_slots")
    normalized_input = {
        "total": runner.get("total"),
        "running": runner.get("running", 0),
        "queued": runner.get("queued", 0),
        "confidence": confidence,
        "source": source,
        "observed_at": observed_at,
        "oldest_age_seconds": runner.get("oldest_age_seconds"),
    }
    normalized = capacity_module.normalize_observation(platform, normalized_input)
    capacity = capacity_module.build_capacity(capacity_cfg, platform, normalized, {}, now)
    priority = request["priority"]
    governor = capacity_module.admission_decision(capacity_cfg, capacity, priority, validated["runner_slots"])
    policy = contract_cfg["dispatch_admission"]
    capacity_reason = _reason_for_capacity(capacity.__dict__, policy.get("minimum_confidence", "medium"))

    # The contract layer is stricter than legacy critical-only fallback: stale,
    # unknown, or weak evidence cannot auto-admit, even for priority 1.
    if capacity_reason:
        outcome = "require-review" if priority == 1 or capacity_reason == "capacity-unknown" else "defer"
        reason = capacity_reason
    elif governor["admitted"]:
        outcome, reason = "admit", "capacity-available"
    else:
        outcome, reason = "defer", governor["reason"]

    unsupported = sorted(set(dimensions) - {"runner_slots"})
    if unsupported:
        outcome, reason = "defer", "unsupported-resource-dimension"
    if validated["api_quota_calls"] not in (None, 0):
        outcome, reason = "defer", "api-quota-evidence-required"
    if authorization == "denied":
        outcome, reason = "reject", "authorization-denied"
    elif authorization == "not-evaluated" and outcome == "admit":
        outcome, reason = "require-review", "authorization-not-evaluated"
    elif authorization == "not-evaluated" and outcome in {"defer", "require-review"}:
        reason = reason + ";authorization-not-evaluated"

    return {
        "contract_version": 1,
        "decision": outcome,
        "reason_code": reason,
        "work_id": request["work_id"],
        "priority": priority,
        "priority_source": request["priority_source"],
        "capacity": {
            "platform": platform,
            "scope": scope,
            "source": capacity.source,
            "observed_at": capacity.observed_at,
            "fresh": capacity.fresh,
            "confidence": capacity.confidence,
            "coverage": coverage,
            "runner_slots": {
                "requested": validated["runner_slots"],
                "available": capacity.available,
                "physical_available": capacity.physical_available,
                "reserved": capacity.reserved,
                "total": capacity.total,
                "running": capacity.running,
                "queued": capacity.queued,
            },
            "governor_advisory": governor,
        },
        "api_quota": {
            "requested_calls": validated["api_quota_calls"],
            "evaluated": validated["api_quota_calls"] in (None, 0),
            "authority": "quota-reserve",
        },
        "runner_placement_proposal": {
            "status": "proposal-only" if outcome == "admit" else "not-produced",
            "mutation_performed": False,
        },
        "authorization": {
            "authority": "global-authorization-gate",
            "status": authorization,
            "priority_grants_authority": False,
        },
        "advisory_only": True,
        "provider_mutations": False,
        "evaluated_at": now.astimezone(timezone.utc).isoformat().replace("+00:00", "Z"),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    classify = sub.add_parser("classify-workflow")
    classify.add_argument("workflow_name")
    dispatch = sub.add_parser("dispatch-priority")
    dispatch.add_argument("--priority", type=int)
    simulate = sub.add_parser("simulate")
    simulate.add_argument("--request", required=True, help="JSON resource-request fixture")
    simulate.add_argument("--observation", required=True, help="JSON capacity-observation fixture")
    simulate.add_argument("--authorization", choices=tuple(VALID_AUTH), default="not-evaluated")
    args = parser.parse_args(argv)
    try:
        contract_cfg = read_yaml(CONTRACT_CONFIG)
        if args.command == "classify-workflow":
            result = resolve_workflow_tier(args.workflow_name, read_yaml(TIER_CONFIG))
        elif args.command == "dispatch-priority":
            result = resolve_dispatch_priority(args.priority, contract_cfg)
        else:
            request = json.loads(Path(args.request).read_text(encoding="utf-8"))
            observation = json.loads(Path(args.observation).read_text(encoding="utf-8"))
            result = simulate_admission(request, observation, args.authorization)
        json.dump(result, sys.stdout, sort_keys=True)
        sys.stdout.write("\n")
        return 0
    except ContractError as exc:
        print(f"[priority-capacity-contracts][error] {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
