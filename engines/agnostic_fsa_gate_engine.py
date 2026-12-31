"""Offline, deterministic, non-authorizing gate aggregation.

This module evaluates supplied evidence only. It never discovers or executes
provider workflows, calls APIs, changes repository state, or grants permission.
"""
from __future__ import annotations

from datetime import datetime, timezone
import json
from typing import Any, Iterable, Mapping

ENGINE_ID = "agnostic-fsa-gate-engine"
ENGINE_VERSION = "0.1.0"
STATUSES = {
    "pass", "fail", "blocked", "pending", "skipped",
    "not_applicable", "stale", "unknown", "error", "advisory",
}
LIFECYCLE = {
    "proposed", "pending", "registered", "validating",
    "active", "suspended", "deprecated", "retired", "unknown",
}


class GateContractError(ValueError):
    """Raised when gate contracts are malformed or ambiguous."""


def _nonempty(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _parse_time(value: Any) -> datetime:
    if not _nonempty(value):
        raise GateContractError("observed_at must be an ISO-8601 timestamp")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except (TypeError, ValueError) as exc:
        raise GateContractError("observed_at is not valid ISO-8601") from exc
    if parsed.tzinfo is None:
        raise GateContractError("observed_at must include a timezone")
    return parsed.astimezone(timezone.utc)


def _subject_key(subject: Mapping[str, Any]) -> str:
    required = ("provider", "host", "repository", "revision")
    missing = [key for key in required if not _nonempty(subject.get(key))]
    if missing:
        raise GateContractError("subject is missing: " + ", ".join(missing))
    return json.dumps(subject, sort_keys=True, separators=(",", ":"), ensure_ascii=True)


def _applies(descriptor: Mapping[str, Any], subject: Mapping[str, Any]) -> bool | None:
    applicability = descriptor.get("applicability", {})
    if not isinstance(applicability, dict):
        raise GateContractError(f"{descriptor.get('gate_id')}: applicability must be an object")
    subject_types = applicability.get("subject_types", [])
    operations = applicability.get("operations", [])
    if not isinstance(subject_types, list) or not all(_nonempty(x) for x in subject_types):
        raise GateContractError(f"{descriptor.get('gate_id')}: subject_types must be strings")
    if not isinstance(operations, list) or not all(_nonempty(x) for x in operations):
        raise GateContractError(f"{descriptor.get('gate_id')}: operations must be strings")
    if subject_types and not _nonempty(subject.get("subject_type")):
        return None
    if operations and not _nonempty(subject.get("operation")):
        return None
    if subject_types and subject.get("subject_type") not in subject_types:
        return False
    if operations and subject.get("operation") not in operations:
        return False
    return True


def _subject_matches(candidate: Any, expected_key: str) -> bool:
    if not isinstance(candidate, Mapping):
        return False
    try:
        return _subject_key(candidate) == expected_key
    except GateContractError:
        return False


def _topological_order(descriptors: Mapping[str, Mapping[str, Any]]) -> list[str]:
    visiting: set[str] = set()
    visited: set[str] = set()
    ordered: list[str] = []

    def visit(gate_id: str) -> None:
        if gate_id in visiting:
            raise GateContractError(f"dependency cycle detected at {gate_id}")
        if gate_id in visited:
            return
        visiting.add(gate_id)
        dependencies = descriptors[gate_id].get("dependencies", [])
        if not isinstance(dependencies, list) or not all(_nonempty(x) for x in dependencies):
            raise GateContractError(f"{gate_id}: dependencies must be a list of gate IDs")
        for dependency in sorted(dependencies):
            if dependency not in descriptors:
                raise GateContractError(f"{gate_id}: missing dependency {dependency}")
            visit(dependency)
        visiting.remove(gate_id)
        visited.add(gate_id)
        ordered.append(gate_id)

    for gate_id in sorted(descriptors):
        visit(gate_id)
    return ordered


def _validate_descriptor(item: Mapping[str, Any]) -> None:
    for key in ("gate_id", "contract_version", "owner", "category"):
        if not _nonempty(item.get(key)):
            raise GateContractError(f"descriptor requires non-empty {key}")
    if not isinstance(item.get("required"), bool):
        raise GateContractError(f"{item['gate_id']}: required must be boolean")
    lifecycle = item.get("lifecycle", "pending")
    if not isinstance(lifecycle, str) or lifecycle not in LIFECYCLE:
        raise GateContractError(f"{item['gate_id']}: invalid lifecycle {lifecycle!r}")
    if not isinstance(item.get("dependencies", []), list):
        raise GateContractError(f"{item['gate_id']}: dependencies must be a list")


def aggregate_gates(
    descriptors: Iterable[Mapping[str, Any]],
    results: Iterable[Mapping[str, Any]],
    subject: Mapping[str, Any],
    *,
    now: str,
    max_age_seconds: int = 86400,
) -> dict[str, Any]:
    """Aggregate exact-subject gate evidence without performing authorization."""
    if not isinstance(subject, Mapping):
        raise GateContractError("subject must be an object")
    subject_key = _subject_key(subject)
    if isinstance(max_age_seconds, bool) or not isinstance(max_age_seconds, int) or max_age_seconds < 0:
        raise GateContractError("max_age_seconds must be a non-negative integer")
    current_time = _parse_time(now)

    descriptor_map: dict[str, Mapping[str, Any]] = {}
    for descriptor in descriptors:
        if not isinstance(descriptor, Mapping):
            raise GateContractError("each descriptor must be an object")
        _validate_descriptor(descriptor)
        gate_id = descriptor["gate_id"]
        if gate_id in descriptor_map:
            raise GateContractError(f"duplicate gate_id: {gate_id}")
        descriptor_map[gate_id] = descriptor

    if not descriptor_map:
        raise GateContractError("at least one gate descriptor is required")
    order = _topological_order(descriptor_map)
    result_map: dict[str, Mapping[str, Any]] = {}
    for result in results:
        if not isinstance(result, Mapping):
            raise GateContractError("each result must be an object")
        gate_id = result.get("gate_id")
        if not _nonempty(gate_id):
            raise GateContractError("result requires gate_id")
        if gate_id in result_map:
            raise GateContractError(f"duplicate result for gate_id: {gate_id}")
        if gate_id not in descriptor_map:
            raise GateContractError(f"result supplied for undeclared gate: {gate_id}")
        result_map[gate_id] = result

    evaluated: dict[str, dict[str, Any]] = {}
    for gate_id in order:
        descriptor = descriptor_map[gate_id]
        required = descriptor["required"]
        lifecycle = descriptor.get("lifecycle", "pending")
        if lifecycle != "active":
            evidence = result_map.get(gate_id)
            evaluated[gate_id] = {
                "gate_id": gate_id,
                "owner": descriptor["owner"],
                "contract_version": descriptor["contract_version"],
                "status": "pending",
                "required": required,
                "reason": f"gate lifecycle is {lifecycle!r}; only active gates may report a passing evaluation",
                "source_status": evidence.get("status") if isinstance(evidence, Mapping) else None,
                "evidence": list(evidence.get("evidence", [])) if isinstance(evidence, Mapping) and isinstance(evidence.get("evidence"), list) else [],
                "evaluator_id": evidence.get("evaluator_id") if isinstance(evidence, Mapping) else None,
                "evaluator_version": evidence.get("evaluator_version") if isinstance(evidence, Mapping) else None,
                "observed_at": evidence.get("observed_at") if isinstance(evidence, Mapping) else None,
                "expires_at": evidence.get("expires_at") if isinstance(evidence, Mapping) else None,
            }
            continue
        applicability = _applies(descriptor, subject)
        if applicability is False:
            evaluated[gate_id] = {
                "gate_id": gate_id,
                "owner": descriptor["owner"],
                "contract_version": descriptor["contract_version"],
                "status": "not_applicable",
                "required": required,
                "reason": "explicit descriptor applicability selectors do not match subject",
                "source_status": None,
                "evidence": [],
                "evaluator_id": None,
                "evaluator_version": None,
                "observed_at": None,
            }
            continue
        if applicability is None:
            evaluated[gate_id] = {
                "gate_id": gate_id,
                "owner": descriptor["owner"],
                "contract_version": descriptor["contract_version"],
                "status": "unknown",
                "required": required,
                "reason": "subject lacks fields required to determine applicability",
                "source_status": None,
                "evidence": [],
                "evaluator_id": None,
                "evaluator_version": None,
                "observed_at": None,
            }
            continue

        evidence = result_map.get(gate_id)
        if evidence is None:
            status, reason, source_status = "unknown", "required evidence record is missing", None
        elif evidence.get("contract_version") != descriptor["contract_version"]:
            status, reason, source_status = "unknown", "contract version mismatch", evidence.get("status")
        elif not _nonempty(evidence.get("evaluator_id")) or not _nonempty(evidence.get("evaluator_version")):
            status, reason, source_status = "unknown", "evaluator identity/version is missing", evidence.get("status")
        elif not isinstance(evidence.get("evidence"), list):
            status, reason, source_status = "unknown", "evidence references must be an array", evidence.get("status")
        elif not _subject_matches(evidence.get("subject"), subject_key):
            status, reason, source_status = "unknown", "evidence subject/revision mismatch", evidence.get("status")
        elif not isinstance(evidence.get("status"), str) or evidence.get("status") not in STATUSES:
            status, reason, source_status = "unknown", "unrecognized evidence status", evidence.get("status")
        else:
            source_status = evidence["status"]
            try:
                observed = _parse_time(evidence.get("observed_at"))
                expires_at = evidence.get("expires_at")
                expiry = _parse_time(expires_at) if expires_at is not None else None
                age = (current_time - observed).total_seconds()
                if age < 0:
                    status, reason = "unknown", "evidence timestamp is in the future"
                elif expiry is not None and expiry < observed:
                    status, reason = "unknown", "evidence expiry precedes observation time"
                elif expiry is not None and current_time > expiry:
                    status, reason = "stale", "evidence has expired"
                elif age > max_age_seconds:
                    status, reason = "stale", "evidence exceeds freshness window"
                elif source_status == "pass" and (
                    not isinstance(evidence.get("evidence"), list) or not evidence["evidence"]
                ):
                    status, reason = "unknown", "pass result has no evidence references"
                elif source_status == "not_applicable":
                    status, reason = "unknown", "not_applicable must come from descriptor selectors"
                elif source_status == "skipped":
                    status, reason = ("blocked", "required gate was skipped") if required else ("advisory", "optional gate was skipped")
                elif source_status == "advisory" and required:
                    status, reason = "blocked", "advisory evidence cannot satisfy a required gate"
                else:
                    status, reason = source_status, evidence.get("reason", "")
            except GateContractError as exc:
                status, reason = "unknown", str(exc)

        dependencies = descriptor.get("dependencies", [])
        unmet = [dep for dep in dependencies if evaluated[dep]["status"] not in {"pass", "not_applicable"}]
        if unmet and status == "pass":
            status, reason = "blocked", "dependency not satisfied: " + ", ".join(unmet)

        evaluated[gate_id] = {
            "gate_id": gate_id,
            "owner": descriptor["owner"],
            "contract_version": descriptor["contract_version"],
            "status": status,
            "required": required,
            "reason": reason,
            "source_status": source_status,
            "evidence": list(evidence.get("evidence", [])) if isinstance(evidence, Mapping) and isinstance(evidence.get("evidence"), list) else [],
            "evaluator_id": evidence.get("evaluator_id") if isinstance(evidence, Mapping) else None,
            "evaluator_version": evidence.get("evaluator_version") if isinstance(evidence, Mapping) else None,
            "observed_at": evidence.get("observed_at") if isinstance(evidence, Mapping) else None,
            "expires_at": evidence.get("expires_at") if isinstance(evidence, Mapping) else None,
        }

    required_statuses = [item["status"] for item in evaluated.values() if item["required"]]
    precedence = ("fail", "blocked", "stale", "unknown", "error", "pending")
    overall = next((status for status in precedence if status in required_statuses), "pass")
    if not required_statuses:
        overall = "pass"
    return {
        "engine_id": ENGINE_ID,
        "engine_version": ENGINE_VERSION,
        "subject": dict(subject),
        "status": overall,
        "report_only": True,
        "authorization": "not_evaluated",
        "merge_permission": "not_evaluated",
        "execution_permission": "not_evaluated",
        "evaluation_order": order,
        "gates": [evaluated[gate_id] for gate_id in order],
    }
