"""Deterministic, offline dependency planner for FSA integration sequencing.

Consumes canonical component descriptors and readiness evidence references.
It does not discover providers, authorize operations, dispatch workflows, mutate
resources, activate writers, or replace #962 lifecycle orchestration.
"""
from __future__ import annotations

import hashlib
import json
from typing import Any, Mapping


_LIFECYCLE_GATES = {
    "source_integration": "not_started",
    "runtime_deployment": "not_started",
    "workflow_activation": "not_started",
    "writer_activation": "not_started",
    "downstream_propagation": "not_started",
}


def _canonical(value: Any) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False,
                      allow_nan=False).encode("utf-8")


def _text(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _blocked_result(blockers: list[str], policy_revision: Any = None) -> dict[str, Any]:
    """Return the same schema-shaped envelope for every invalid input."""
    return {
        "schema_version": "1.0",
        "policy_revision": policy_revision if _text(policy_revision) else None,
        "status": "blocked",
        "waves": [],
        "components": [],
        "blockers": sorted(set(blockers)),
        "lifecycle_gates": dict(_LIFECYCLE_GATES),
        "execution": "not_performed",
        "authorization": "not_requested",
        "plan_digest": None,
    }


def _component_errors(component: Any) -> list[str]:
    if not isinstance(component, Mapping):
        return ["component must be an object"]
    errors = []
    for key in ("id", "revision"):
        if not _text(component.get(key)):
            errors.append(f"{key} must be a non-empty string")
    value = component.get("dependencies")
    if not isinstance(value, list) or any(not _text(x) for x in value):
        errors.append("dependencies must be an array of non-empty strings")
    elif len(value) != len(set(value)):
        errors.append("dependencies must not contain duplicates")
    for key in ("contract_versions", "requires_contracts"):
        value = component.get(key, {})
        if not isinstance(value, Mapping) or any(not _text(k) or not _text(v) for k, v in value.items()):
            errors.append(f"{key} must be a string-to-string object")
    readiness = component.get("readiness")
    if not isinstance(readiness, Mapping):
        errors.append("readiness must be an object")
    else:
        state = readiness.get("state")
        if state not in ("ready", "blocked", "unknown"):
            errors.append("readiness.state must be ready, blocked, or unknown")
        refs = readiness.get("evidence_refs", [])
        if not isinstance(refs, list) or any(not _text(x) for x in refs):
            errors.append("readiness.evidence_refs must be an array of non-empty strings")
        elif state == "ready" and (
            not refs or not _text(readiness.get("source_revision"))
            or readiness.get("source_revision") != component.get("revision")
        ):
            errors.append("ready components require evidence_refs and exact source_revision")
    return errors


def build_plan(document: Mapping[str, Any]) -> dict[str, Any]:
    """Build a stable dependency plan; any uncertainty blocks the plan."""
    if not isinstance(document, Mapping) or document.get("schema_version") != "1.0":
        return _blocked_result(["unsupported or missing schema_version"])

    errors: list[str] = []
    policy_revision = document.get("policy_revision")
    if not _text(policy_revision):
        errors.append("policy_revision must be a non-empty string")
    raw = document.get("components")
    if not isinstance(raw, list) or not raw:
        errors.append("components must be a non-empty array")
        raw = []
    by_id: dict[str, Mapping[str, Any]] = {}
    for index, component in enumerate(raw):
        errors.extend(f"components[{index}]: {item}" for item in _component_errors(component))
        if isinstance(component, Mapping) and _text(component.get("id")):
            cid = component["id"]
            if cid in by_id:
                errors.append(f"duplicate component id: {cid}")
            else:
                by_id[cid] = component
    if errors:
        return _blocked_result(errors, policy_revision)

    blockers: list[str] = []
    for cid, component in by_id.items():
        for dep in component["dependencies"]:
            if dep not in by_id:
                blockers.append(f"{cid}: missing dependency {dep}")
        provided: dict[str, set[str]] = {}
        for dep in component["dependencies"]:
            if dep in by_id:
                for contract, version in by_id[dep].get("contract_versions", {}).items():
                    provided.setdefault(contract, set()).add(version)
        for contract, required in component.get("requires_contracts", {}).items():
            actual_versions = provided.get(contract, set())
            if actual_versions != {required}:
                actual = ", ".join(sorted(actual_versions)) if actual_versions else "missing"
                blockers.append(f"{cid}: dependency contract {contract} requires exactly {required}, found {actual}")
        state = component["readiness"]["state"]
        if state != "ready":
            blockers.append(f"{cid}: readiness is {state}")

    remaining = set(by_id)
    completed: set[str] = set()
    waves: list[list[str]] = []
    while remaining:
        wave = sorted(cid for cid in remaining
                      if set(by_id[cid]["dependencies"]).issubset(completed))
        if not wave:
            blockers.append("dependency cycle or unresolved dependency chain: " + ", ".join(sorted(remaining)))
            break
        waves.append(wave)
        completed.update(wave)
        remaining.difference_update(wave)

    wave_by_id = {cid: wave_index for wave_index, wave in enumerate(waves) for cid in wave}
    ordered = []
    for cid in sorted(by_id, key=lambda item: (wave_by_id.get(item, len(waves)), item)):
        component = by_id[cid]
        ordered.append({
            "id": cid,
            "revision": component["revision"],
            "dependencies": sorted(component["dependencies"]),
            "contract_versions": dict(sorted(component.get("contract_versions", {}).items())),
            "readiness": component["readiness"]["state"],
            "readiness_evidence_refs": sorted(component["readiness"].get("evidence_refs", [])),
            "wave": wave_by_id.get(cid),
        })
    plan = {
        "schema_version": "1.0",
        "policy_revision": policy_revision,
        "status": "ready_to_validate" if not blockers else "blocked",
        "waves": waves,
        "components": ordered,
        "blockers": sorted(set(blockers)),
        "lifecycle_gates": dict(_LIFECYCLE_GATES),
        "execution": "not_performed",
        "authorization": "not_requested",
    }
    plan["plan_digest"] = hashlib.sha256(_canonical(plan)).hexdigest()
    return plan


def validate_plan_identity(plan: Mapping[str, Any]) -> bool:
    """Check the deterministic digest without trusting any status claim."""
    if not isinstance(plan, Mapping) or not _text(plan.get("plan_digest")):
        return False
    candidate = dict(plan)
    supplied = candidate.pop("plan_digest")
    try:
        calculated = hashlib.sha256(_canonical(candidate)).hexdigest()
    except (TypeError, ValueError):
        return False
    return supplied == calculated
