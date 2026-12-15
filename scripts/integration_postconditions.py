"""Integration-specific evidence adapter over the canonical #1060 Postflight evaluator.

This module validates the stronger provider/target/component identity and
independent-observation requirements, then delegates acceptance-criteria
evaluation to scripts/operation_lifecycle.py. It is not a second postflight
engine, collector, authorization gate, or mutation lifecycle.
"""
from __future__ import annotations

import hashlib
import importlib.util
import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping

try:
    from . import operation_lifecycle
except ImportError:  # direct script/test loading
    _spec = importlib.util.spec_from_file_location(
        "fsa_operation_lifecycle", Path(__file__).resolve().with_name("operation_lifecycle.py")
    )
    if _spec is None or _spec.loader is None:
        raise ImportError("canonical operation_lifecycle.py is unavailable")
    operation_lifecycle = importlib.util.module_from_spec(_spec)
    _spec.loader.exec_module(operation_lifecycle)

_SHA256 = re.compile(r"^[a-fA-F0-9]{64}$")
_EXECUTION_STATES = {"completed", "ambiguous", "partial", "failed", "unknown"}


def _nonempty(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _canonical(value: Any) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False,
                      allow_nan=False).encode("utf-8")


def _parse_time(value: Any) -> datetime | None:
    if not isinstance(value, str):
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        return None
    return parsed.astimezone(timezone.utc)


def _revision_identity(revisions: Mapping[str, Any]) -> str:
    return hashlib.sha256(_canonical(dict(sorted(revisions.items())))).hexdigest()


def _target_identity(plan: Mapping[str, Any]) -> str:
    return json.dumps(
        {"provider": plan["provider"], "instance": plan["instance"], "target_id": plan["target_id"]},
        sort_keys=True, separators=(",", ":"), ensure_ascii=False,
    )


def _operation_for_plan(plan: Mapping[str, Any]) -> dict[str, Any]:
    return {
        "schema_version": "1.0",
        "operation_id": plan["operation_id"],
        "operation_type": "integration_postcondition_verification",
        "target": _target_identity(plan),
        "revision": _revision_identity(plan["component_revisions"]),
        "acceptance_criteria": [item["id"] for item in plan["required_postconditions"]],
        "policy": {"required_evidence": []},
    }


def _validate_sequence_plan(sequence_plan: Any, component_revisions: Any) -> list[str]:
    """Validate the complete #1049 planner envelope without reimplementing planning."""
    errors: list[str] = []
    if not isinstance(sequence_plan, Mapping):
        return ["sequence_plan must be an object when supplied"]
    if sequence_plan.get("schema_version") != "1.0":
        errors.append("sequence_plan schema_version must be '1.0'")
    if not _nonempty(sequence_plan.get("policy_revision")):
        errors.append("sequence_plan policy_revision must be a non-empty string")
    if sequence_plan.get("status") != "ready_to_validate":
        errors.append("sequence_plan must be ready_to_validate before postconditions can be evaluated")
    if sequence_plan.get("execution") != "not_performed" or sequence_plan.get("authorization") != "not_requested":
        errors.append("sequence_plan must remain non-executing and must not claim authorization")
    digest = sequence_plan.get("plan_digest")
    if not isinstance(digest, str) or not _SHA256.fullmatch(digest):
        errors.append("sequence_plan.plan_digest must be a SHA-256 hex digest")
    else:
        unsigned = dict(sequence_plan)
        unsigned.pop("plan_digest", None)
        try:
            expected = hashlib.sha256(_canonical(unsigned)).hexdigest()
        except (TypeError, ValueError):
            expected = None
        if digest != expected:
            errors.append("sequence_plan plan_digest does not match its canonical content")

    blockers = sequence_plan.get("blockers")
    if not isinstance(blockers, list) or blockers:
        errors.append("sequence_plan must contain an empty blockers array")
    gates = sequence_plan.get("lifecycle_gates")
    expected_gates = {
        "source_integration", "runtime_deployment", "workflow_activation",
        "writer_activation", "downstream_propagation",
    }
    if (not isinstance(gates, Mapping) or set(gates) != expected_gates
            or any(value != "not_started" for value in gates.values())):
        errors.append("sequence_plan lifecycle_gates must keep every integration/activation gate not_started")

    components = sequence_plan.get("components")
    derived: dict[str, str] = {}
    component_by_id: dict[str, Mapping[str, Any]] = {}
    if not isinstance(components, list) or not components:
        errors.append("sequence_plan.components must be a non-empty array")
        components = []
    for component in components:
        if (not isinstance(component, Mapping) or not _nonempty(component.get("id"))
                or not _nonempty(component.get("revision"))):
            errors.append("each sequence_plan component requires a stable id and exact revision")
            continue
        cid = component["id"]
        if cid in derived:
            errors.append(f"sequence_plan contains duplicate component id: {cid}")
            continue
        derived[cid] = component["revision"]
        component_by_id[cid] = component
        if component.get("readiness") != "ready":
            errors.append(f"sequence_plan component {cid} is not ready")
        refs = component.get("readiness_evidence_refs")
        if not isinstance(refs, list) or not refs or any(not _nonempty(ref) for ref in refs):
            errors.append(f"sequence_plan component {cid} lacks readiness evidence references")
        deps = component.get("dependencies")
        if not isinstance(deps, list) or any(not _nonempty(dep) for dep in deps) or len(deps) != len(set(deps)):
            errors.append(f"sequence_plan component {cid} has malformed dependencies")
        contracts = component.get("contract_versions")
        if not isinstance(contracts, Mapping) or any(not _nonempty(k) or not _nonempty(v) for k, v in contracts.items()):
            errors.append(f"sequence_plan component {cid} has malformed contract_versions")

    if isinstance(component_revisions, Mapping) and derived != dict(component_revisions):
        errors.append("sequence_plan component identities/revisions do not exactly match plan.component_revisions")

    waves = sequence_plan.get("waves")
    wave_index: dict[str, int] = {}
    if not isinstance(waves, list) or not waves:
        errors.append("sequence_plan.waves must be a non-empty array")
    else:
        for index, wave in enumerate(waves):
            if not isinstance(wave, list) or not wave:
                errors.append("sequence_plan waves must contain non-empty component arrays")
                continue
            if any(not _nonempty(cid) for cid in wave) or len(wave) != len(set(wave)):
                errors.append(f"sequence_plan wave {index} contains malformed or duplicate component IDs")
                continue
            for cid in wave:
                if cid in wave_index:
                    errors.append(f"sequence_plan component {cid} appears in multiple waves")
                wave_index[cid] = index
        if set(wave_index) != set(component_by_id):
            errors.append("sequence_plan waves must contain every component exactly once")
        for cid, component in component_by_id.items():
            if component.get("wave") != wave_index.get(cid):
                errors.append(f"sequence_plan component {cid} wave index does not match waves")
            deps = component.get("dependencies")
            if isinstance(deps, list):
                for dep in deps:
                    if dep not in component_by_id:
                        errors.append(f"sequence_plan component {cid} references unknown dependency {dep}")
                    elif dep in wave_index and cid in wave_index and wave_index[dep] >= wave_index[cid]:
                        errors.append(f"sequence_plan dependency {dep} is not in an earlier wave than {cid}")
    return errors

def validate_envelope(record: Mapping[str, Any]) -> list[str]:
    """Validate integration identity before delegating to canonical postflight."""
    errors: list[str] = []
    if not isinstance(record, Mapping):
        return ["request must be an object"]
    if record.get("schema_version") != "1.0":
        errors.append("schema_version must be '1.0'")
    plan = record.get("plan")
    if not isinstance(plan, Mapping):
        errors.append("plan must be an object")
        plan = {}
    for field in ("provider", "instance", "target_id", "operation_id"):
        if not _nonempty(plan.get(field)):
            errors.append(f"plan.{field} must be a non-empty string")
    if not _nonempty(plan.get("plan_digest")) or not _SHA256.fullmatch(str(plan.get("plan_digest", ""))):
        errors.append("plan.plan_digest must be a SHA-256 hex digest")
    revisions = plan.get("component_revisions")
    if (not isinstance(revisions, Mapping) or not revisions
            or any(not _nonempty(k) or not _nonempty(v) for k, v in revisions.items())):
        errors.append("plan.component_revisions must be a non-empty component-to-revision map")
    if plan.get("execution_status") not in ("completed", "ambiguous", "partial", "failed", "unknown"):
        errors.append("plan.execution_status must be completed, ambiguous, partial, failed, or unknown")

    if "sequence_plan" in record:
        errors.extend(_validate_sequence_plan(record.get("sequence_plan"), revisions))

    preflight = record.get("preflight")
    if not isinstance(preflight, Mapping):
        errors.append("preflight must be the correlated #1060 preflight result")
    else:
        if preflight.get("operation_id") != plan.get("operation_id"):
            errors.append("preflight operation_id does not match plan")
        if preflight.get("target") != _target_identity(plan):
            errors.append("preflight target does not match provider/instance/target identity")
        if isinstance(revisions, Mapping) and preflight.get("revision") != _revision_identity(revisions):
            errors.append("preflight revision does not match component revision map")
        if preflight.get("status") not in ("ready", "ready_with_warnings"):
            errors.append("preflight status is not execution-ready")
        if not _nonempty(preflight.get("result_digest")) or not _SHA256.fullmatch(str(preflight.get("result_digest", ""))):
            errors.append("preflight result_digest must be a SHA-256 hex digest")
        authority = preflight.get("authority")
        if (not isinstance(authority, Mapping) or authority.get("read_only") is not True
                or authority.get("operation_authorized") is not False
                or authority.get("mutation_performed") is not False):
            errors.append("preflight must retain the canonical read-only/no-authorization authority declaration")

    required = record.get("required_postconditions")
    if not isinstance(required, list) or not required:
        errors.append("required_postconditions must be a non-empty array")
    elif any(not isinstance(item, Mapping) or not _nonempty(item.get("id"))
             or not _nonempty(item.get("expected_state")) for item in required):
        errors.append("each required postcondition needs non-empty id and expected_state")
    elif len({item["id"] for item in required}) != len(required):
        errors.append("required_postconditions IDs must be unique")

    observations = record.get("observations")
    if not isinstance(observations, list):
        errors.append("observations must be an array")
    elif any(not isinstance(item, Mapping) or not _nonempty(item.get("postcondition_id"))
             for item in observations):
        errors.append("each observation needs a non-empty postcondition_id")
    return errors


def _classify_observation(requirement: Mapping[str, Any], observations: list[Mapping[str, Any]],
                          plan: Mapping[str, Any], now: datetime,
                          max_age_seconds: int) -> tuple[dict[str, Any], dict[str, Any] | None]:
    pid = requirement["id"]
    applicability = requirement.get("applicability")
    if applicability is not None:
        fields = ("rule_id", "rule_version", "owner", "rationale")
        if (not isinstance(applicability, Mapping)
                or applicability.get("status") != "not_applicable"
                or any(not _nonempty(applicability.get(field)) for field in fields)):
            return ({"postcondition_id": pid, "outcome": "unverifiable",
                     "reason": "not_applicable requires a versioned rule ID, rule version, owner, and rationale.",
                     "evidence_id": None}, None)
        return ({"postcondition_id": pid, "outcome": "not_applicable",
                 "reason": "A declared owner-approved applicability rule excludes this postcondition.",
                 "evidence_id": None}, None)

    matches = [item for item in observations if item.get("postcondition_id") == pid]
    if not matches:
        return ({"postcondition_id": pid, "outcome": "unverifiable",
                 "reason": "No observation was supplied for this required postcondition.",
                 "evidence_id": None}, None)
    if len(matches) != 1:
        return ({"postcondition_id": pid, "outcome": "ambiguous",
                 "reason": "Multiple observations were supplied for the same postcondition.",
                 "evidence_id": None}, None)

    obs = matches[0]
    evidence_id = obs.get("evidence_id") if _nonempty(obs.get("evidence_id")) else None
    for field in ("provider", "instance", "target_id", "operation_id", "plan_digest"):
        if obs.get(field) != plan.get(field):
            return ({"postcondition_id": pid, "outcome": "ambiguous",
                     "reason": f"Observation {field} does not match the immutable plan identity.",
                     "evidence_id": evidence_id}, None)
    if obs.get("component_revisions") != plan.get("component_revisions"):
        return ({"postcondition_id": pid, "outcome": "ambiguous",
                 "reason": "Observed component revisions do not exactly match the plan revisions.",
                 "evidence_id": evidence_id}, None)

    special = obs.get("collection_status")
    if special in ("inaccessible", "unsupported"):
        return ({"postcondition_id": pid, "outcome": special,
                 "reason": f"Read-only observation reports {special}.",
                 "evidence_id": evidence_id}, None)

    stamp = _parse_time(obs.get("observed_at"))
    if stamp is None:
        return ({"postcondition_id": pid, "outcome": "unverifiable",
                 "reason": "Observation timestamp is missing, invalid, or lacks a timezone.",
                 "evidence_id": evidence_id}, None)
    age = (now - stamp).total_seconds()
    if age < -300:
        return ({"postcondition_id": pid, "outcome": "ambiguous",
                 "reason": "Observation timestamp is materially in the future.",
                 "evidence_id": evidence_id}, None)
    if age > max_age_seconds:
        return ({"postcondition_id": pid, "outcome": "stale",
                 "reason": "Observation exceeds the configured freshness window.",
                 "evidence_id": evidence_id}, None)
    if obs.get("coverage_complete") is not True or obs.get("pagination_complete") is not True:
        return ({"postcondition_id": pid, "outcome": "partial",
                 "reason": "Observation coverage or pagination is incomplete.",
                 "evidence_id": evidence_id}, None)
    if obs.get("collector_read_only") is not True or obs.get("collector_independent") is not True:
        return ({"postcondition_id": pid, "outcome": "unverifiable",
                 "reason": "A distinct read-only observation path is required for independent verification.",
                 "evidence_id": evidence_id}, None)
    if not _nonempty(obs.get("collector_id")) or not _nonempty(obs.get("collector_version")):
        return ({"postcondition_id": pid, "outcome": "unverifiable",
                 "reason": "Collector identity and version are required.",
                 "evidence_id": evidence_id}, None)
    if not evidence_id or not _SHA256.fullmatch(str(obs.get("evidence_digest", ""))):
        return ({"postcondition_id": pid, "outcome": "unverifiable",
                 "reason": "A stable evidence ID and SHA-256 digest are required.",
                 "evidence_id": evidence_id}, None)
    if not _nonempty(obs.get("observed_state")):
        return ({"postcondition_id": pid, "outcome": "unverifiable",
                 "reason": "Observed state is absent.",
                 "evidence_id": evidence_id}, None)

    revision = _revision_identity(plan["component_revisions"])
    evidence = {
        "evidence_id": evidence_id,
        "kind": pid,
        "status": "observed",
        "source": f"{obs['collector_id']}@{obs['collector_version']}",
        "revision": revision,
        "locator": f"evidence:{evidence_id}",
        "digest": obs["evidence_digest"],
        "summary": str(obs["observed_state"]),
    }
    result = {"postcondition_id": pid,
              "outcome": "candidate" if obs["observed_state"] == requirement["expected_state"] else "failed",
              "reason": "Observation passed identity, freshness, coverage, collector, and digest checks.",
              "evidence_id": evidence_id}
    return result, evidence


def evaluate(record: Mapping[str, Any], *, now: datetime | None = None,
             max_age_seconds: int = 3600) -> dict[str, Any]:
    """Apply integration-specific trust checks, then delegate to #1060 Postflight."""
    errors = validate_envelope(record)
    if errors:
        return {"schema_version": "1.0", "outcome": "unverifiable", "results": [],
                "limitations": errors, "verified_count": 0, "required_count": 0,
                "canonical_postflight": None}
    if not isinstance(max_age_seconds, int) or max_age_seconds < 0:
        raise ValueError("max_age_seconds must be a non-negative integer")
    now = now or datetime.now(timezone.utc)
    if now.tzinfo is None:
        raise ValueError("now must be timezone-aware")

    plan = record["plan"]
    operation = _operation_for_plan({**plan, "required_postconditions": record["required_postconditions"]})
    preflight = record["preflight"]
    results = []
    evidence = []
    criteria_results = {}
    for requirement in record["required_postconditions"]:
        result, candidate = _classify_observation(
            requirement, record["observations"], plan, now, max_age_seconds
        )
        results.append(result)
        if candidate is not None:
            evidence.append(candidate)
            criteria_results[requirement["id"]] = (
                "passed" if result["outcome"] == "candidate" else "failed"
            )
        elif result["outcome"] == "not_applicable":
            criteria_results[requirement["id"]] = "passed"
        else:
            criteria_results[requirement["id"]] = "unverifiable"

    canonical = operation_lifecycle.evaluate_postflight(
        operation, preflight, evidence, criteria_results
    )
    for result in results:
        if result["outcome"] == "candidate":
            result["outcome"] = "verified"

    outcomes = {item["outcome"] for item in results}
    execution_status = plan["execution_status"]
    if execution_status == "ambiguous" or execution_status == "unknown":
        overall = "ambiguous"
        limitations = ["Execution outcome is ambiguous/unknown; verified state does not prove an unambiguous execution."]
    elif execution_status == "failed":
        overall = "failed"
        limitations = ["The correlated execution is recorded as failed."]
    elif execution_status == "partial":
        overall = "partial"
        limitations = ["The correlated execution is recorded as partial."]
    elif outcomes == {"not_applicable"}:
        overall = "not_applicable"
        limitations = []
    elif "ambiguous" in outcomes:
        overall, limitations = "ambiguous", []
    elif "stale" in outcomes:
        overall, limitations = "stale", []
    elif "inaccessible" in outcomes:
        overall, limitations = "inaccessible", []
    elif "unsupported" in outcomes:
        overall, limitations = "unsupported", []
    elif "failed" in outcomes or canonical["status"] == "failed":
        overall, limitations = "failed", []
    elif "partial" in outcomes:
        overall, limitations = "partial", []
    elif "unverifiable" in outcomes or canonical["status"] == "unverifiable":
        overall, limitations = "unverifiable", []
    else:
        overall, limitations = "verified", []

    return {
        "schema_version": "1.0",
        "outcome": overall,
        "results": results,
        "limitations": limitations,
        "verified_count": sum(item["outcome"] == "verified" for item in results),
        "required_count": len(results),
        "canonical_postflight": {
            "status": canonical["status"],
            "result_digest": canonical["result_digest"],
            "preflight_digest": canonical["preflight_digest"],
        },
    }
