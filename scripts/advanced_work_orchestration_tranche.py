"""Offline deterministic tranche contracts for Advanced Work Orchestration.

This module is deliberately pure: it has no provider clients, filesystem writes,
workflow dispatch, queue access, or authorization/execution capabilities.
"""
from __future__ import annotations

import hashlib
import json
import re
from typing import Any, Iterable

SHA256_RE = re.compile(r"^[a-f0-9]{64}$")
ALGORITHM_VERSION = "fsa-tranche-sequential-topological-pack-v1"
ITEM_STATES = {
    "pending", "eligible", "blocked", "deferred", "running", "completed",
    "failed", "partial", "unknown", "stale", "cancelled", "not_applicable",
}
TERMINAL_FAILURES = {"failed", "unknown", "stale", "blocked", "cancelled"}
FORBIDDEN_EFFECTS = {
    "authorize", "dispatch", "provider_write", "queue_mutation", "cancel",
    "merge", "publish", "deploy", "release", "workflow_activation",
    "registry_activation", "mirror_propagation",
}


class TrancheError(ValueError):
    """Raised when a tranche input is malformed or unsafe."""


def canonical_json(value: Any) -> bytes:
    """Return the one canonical UTF-8 JSON representation used for digests."""
    return json.dumps(
        value, ensure_ascii=False, sort_keys=True, separators=(",", ":"),
        allow_nan=False,
    ).encode("utf-8")


def sha256_hex(value: Any) -> str:
    return hashlib.sha256(canonical_json(value)).hexdigest()


def _positive_int(value: Any, field: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
        raise TrancheError(f"{field} must be a positive integer")
    return value


def validate_limits(limits: dict[str, Any]) -> dict[str, int]:
    if not isinstance(limits, dict):
        raise TrancheError("limits must be an object")
    allowed = {"max_items", "max_cost_units"}
    if set(limits) - allowed or not allowed.issubset(limits):
        raise TrancheError("limits must contain only max_items and max_cost_units")
    return {key: _positive_int(limits[key], key) for key in sorted(allowed)}


def validate_work_items(
    items: Iterable[dict[str, Any]], *, allow_external_dependencies: bool = False
) -> list[dict[str, Any]]:
    if not isinstance(items, (list, tuple)):
        raise TrancheError("work_items must be a list")
    normalized: list[dict[str, Any]] = []
    seen: set[str] = set()
    for index, item in enumerate(items):
        if not isinstance(item, dict):
            raise TrancheError(f"work_items[{index}] must be an object")
        item_id = item.get("item_id")
        revision = item.get("source_revision")
        scope = item.get("scope")
        dependencies = item.get("depends_on", [])
        priority = item.get("priority", 0)
        cost = item.get("cost_units")
        if (
            not isinstance(item_id, str) or not item_id.strip()
            or item_id != item_id.strip() or len(item_id) > 128
        ):
            raise TrancheError(f"work_items[{index}].item_id must be a trimmed non-empty string of at most 128 characters")
        if item_id in seen:
            raise TrancheError(f"duplicate item_id: {item_id}")
        seen.add(item_id)
        if not isinstance(revision, str) or not SHA256_RE.fullmatch(revision):
            raise TrancheError(f"{item_id}.source_revision must be a lowercase SHA-256")
        if (
            not isinstance(scope, str) or not scope.strip()
            or scope != scope.strip() or len(scope) > 256
        ):
            raise TrancheError(f"{item_id}.scope must be a trimmed non-empty string of at most 256 characters")
        if not isinstance(dependencies, list) or any(
            not isinstance(dep, str) or not dep.strip()
            or dep != dep.strip() or len(dep) > 128
            for dep in dependencies
        ):
            raise TrancheError(f"{item_id}.depends_on must contain trimmed non-empty item IDs of at most 128 characters")
        if len(set(dependencies)) != len(dependencies) or item_id in dependencies:
            raise TrancheError(f"{item_id}.depends_on contains duplicates or self-reference")
        if isinstance(priority, bool) or not isinstance(priority, int):
            raise TrancheError(f"{item_id}.priority must be an integer")
        normalized.append({
            "item_id": item_id,
            "source_revision": revision,
            "scope": scope,
            "depends_on": sorted(dependencies),
            "priority": priority,
            "cost_units": _positive_int(cost, f"{item_id}.cost_units"),
        })
    by_id = {item["item_id"]: item for item in normalized}
    for item in normalized:
        missing = sorted(set(item["depends_on"]) - by_id.keys())
        if missing and not allow_external_dependencies:
            raise TrancheError(f"{item['item_id']} has missing dependencies: {missing}")
    _topological_order(normalized)
    return normalized


def _topological_order(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    by_id = {item["item_id"]: item for item in items}
    remaining = {key: set(item["depends_on"]) & by_id.keys() for key, item in by_id.items()}
    ordered: list[dict[str, Any]] = []
    while remaining:
        ready = [key for key, deps in remaining.items() if not deps]
        if not ready:
            raise TrancheError("dependency cycle detected")
        ready.sort(key=lambda key: (-by_id[key]["priority"], key))
        for key in ready:
            ordered.append(by_id[key])
            remaining.pop(key)
        for deps in remaining.values():
            deps.difference_update(ready)
    return ordered


def qualify_work_items(
    work_items: list[dict[str, Any]],
    evidence_by_item: dict[str, dict[str, Any]],
    *,
    allowed_scopes: list[str],
) -> dict[str, Any]:
    """Qualify items from revision-bound evidence; absence and drift fail closed."""
    items = validate_work_items(work_items)
    if not isinstance(evidence_by_item, dict):
        raise TrancheError("evidence_by_item must be an object")
    if not isinstance(allowed_scopes, list) or any(
        not isinstance(scope, str) or not scope for scope in allowed_scopes
    ):
        raise TrancheError("allowed_scopes must be a list of non-empty strings")
    known = {item["item_id"]: item for item in items}
    results = []
    for item in sorted(items, key=lambda entry: entry["item_id"]):
        reasons: list[str] = []
        if item["scope"] not in allowed_scopes:
            reasons.append("scope_not_allowed")
        evidence = evidence_by_item.get(item["item_id"])
        if not isinstance(evidence, dict):
            reasons.append("evidence_missing")
        else:
            if evidence.get("source_revision") != item["source_revision"]:
                reasons.append("evidence_revision_mismatch")
            digest = evidence.get("evidence_digest")
            if not isinstance(digest, str) or not SHA256_RE.fullmatch(digest):
                reasons.append("evidence_digest_invalid")
            if evidence.get("eligible") is not True:
                reasons.append("evidence_not_eligible")
        for dependency in item["depends_on"]:
            dep_evidence = evidence_by_item.get(dependency)
            dep_item = known[dependency]
            if not isinstance(dep_evidence, dict) or (
                dep_evidence.get("source_revision") != dep_item["source_revision"]
                or dep_evidence.get("eligible") is not True
                or not isinstance(dep_evidence.get("evidence_digest"), str)
                or not SHA256_RE.fullmatch(dep_evidence.get("evidence_digest", ""))
            ):
                reasons.append(f"dependency_not_qualified:{dependency}")
        results.append({
            "item_id": item["item_id"],
            "source_revision": item["source_revision"],
            "status": "eligible" if not reasons else "blocked",
            "reasons": sorted(set(reasons)),
        })
    return {
        "schema_version": "1.0",
        "qualification_algorithm": "fsa-tranche-qualification-v1",
        "results": results,
        "eligible_item_ids": [r["item_id"] for r in results if r["status"] == "eligible"],
        "blocked_item_ids": [r["item_id"] for r in results if r["status"] != "eligible"],
    }


def partition_work_items(
    work_items: list[dict[str, Any]],
    limits: dict[str, Any],
) -> dict[str, Any]:
    """Create stable bounded groups using topological order and deterministic packing."""
    items = validate_work_items(work_items)
    normalized_limits = validate_limits(limits)
    ordered = _topological_order(items)
    tranches: list[dict[str, Any]] = []
    current: list[dict[str, Any]] = []
    current_cost = 0

    def flush() -> None:
        nonlocal current, current_cost
        if not current:
            return
        index = len(tranches) + 1
        tranches.append({
            "tranche_id": f"tranche-{index:04d}",
            "ordinal": index,
            "item_ids": [entry["item_id"] for entry in current],
            "cost_units": current_cost,
            "membership_digest": sha256_hex([
                {"item_id": entry["item_id"], "source_revision": entry["source_revision"]}
                for entry in current
            ]),
        })
        current = []
        current_cost = 0

    for item in ordered:
        if item["cost_units"] > normalized_limits["max_cost_units"]:
            raise TrancheError(f"{item['item_id']} exceeds max_cost_units")
        # Topological traversal preserves prerequisites, including those sealed
        # in earlier tranches.
        if current and (
            len(current) >= normalized_limits["max_items"]
            or current_cost + item["cost_units"] > normalized_limits["max_cost_units"]
        ):
            flush()
        current.append(item)
        current_cost += item["cost_units"]
    flush()
    return {
        "schema_version": "1.0",
        "algorithm_version": ALGORITHM_VERSION,
        "limits": normalized_limits,
        "tranches": tranches,
        "item_count": len(items),
        "partition_digest": sha256_hex({
            "algorithm_version": ALGORITHM_VERSION,
            "limits": normalized_limits,
            "tranches": tranches,
        }),
    }


def seal_tranche(
    tranche_id: str,
    work_items: list[dict[str, Any]],
    limits: dict[str, Any],
    *,
    plan_digest: str,
    dependency_snapshots: dict[str, str] | None = None,
    algorithm_version: str = ALGORITHM_VERSION,
) -> dict[str, Any]:
    if not isinstance(tranche_id, str) or not tranche_id.strip():
        raise TrancheError("tranche_id must be a non-empty string")
    if not isinstance(plan_digest, str) or not SHA256_RE.fullmatch(plan_digest):
        raise TrancheError("plan_digest must be a lowercase SHA-256")
    items = validate_work_items(work_items, allow_external_dependencies=True)
    normalized_limits = validate_limits(limits)
    if len(items) > normalized_limits["max_items"]:
        raise TrancheError("tranche exceeds max_items")
    if sum(item["cost_units"] for item in items) > normalized_limits["max_cost_units"]:
        raise TrancheError("tranche exceeds max_cost_units")
    if not items:
        raise TrancheError("a sealed tranche must contain at least one work item")
    members = [
        {
            "item_id": item["item_id"],
            "source_revision": item["source_revision"],
            "scope": item["scope"],
            "depends_on": item["depends_on"],
            "cost_units": item["cost_units"],
        }
        for item in _topological_order(items)
    ]
    member_ids = {item["item_id"] for item in items}
    external_ids = sorted({
        dependency
        for item in items
        for dependency in item["depends_on"]
        if dependency not in member_ids
    })
    snapshots = dependency_snapshots or {}
    if not isinstance(snapshots, dict) or set(snapshots) != set(external_ids):
        raise TrancheError("dependency_snapshots must exactly cover external dependencies")
    external_dependencies = []
    for dependency in external_ids:
        revision = snapshots[dependency]
        if not isinstance(revision, str) or not SHA256_RE.fullmatch(revision):
            raise TrancheError(f"external dependency {dependency} requires a SHA-256 revision")
        external_dependencies.append({"item_id": dependency, "source_revision": revision})
    manifest = {
        "schema_version": "1.0",
        "tranche_id": tranche_id,
        "algorithm_version": algorithm_version,
        "plan_digest": plan_digest,
        "limits": normalized_limits,
        "members": members,
        "external_dependencies": external_dependencies,
        "membership_digest": sha256_hex({
            "members": members, "external_dependencies": external_dependencies
        }),
        "effects": {
            "authorize": False, "dispatch": False, "provider_write": False,
            "queue_mutation": False, "cancel": False, "merge": False, "publish": False,
            "deploy": False, "release": False, "workflow_activation": False,
            "registry_activation": False, "mirror_propagation": False,
        },
    }
    manifest["manifest_digest"] = sha256_hex(manifest)
    return manifest


def validate_seal(manifest: dict[str, Any]) -> bool:
    """Validate both the digest and the complete closed manifest contract."""
    if not isinstance(manifest, dict):
        return False
    required = {
        "schema_version", "tranche_id", "algorithm_version", "plan_digest",
        "limits", "members", "external_dependencies", "membership_digest",
        "effects", "manifest_digest",
    }
    if set(manifest) != required or manifest.get("schema_version") != "1.0":
        return False
    if (
        not isinstance(manifest.get("tranche_id"), str)
        or not manifest["tranche_id"].strip()
        or len(manifest["tranche_id"]) > 128
    ):
        return False
    if manifest.get("algorithm_version") != ALGORITHM_VERSION:
        return False
    if not isinstance(manifest.get("plan_digest"), str) or not SHA256_RE.fullmatch(manifest["plan_digest"]):
        return False
    try:
        validate_limits(manifest.get("limits"))
    except TrancheError:
        return False
    members = manifest.get("members")
    if not isinstance(members, list) or not members:
        return False
    member_ids: set[str] = set()
    for member in members:
        if not isinstance(member, dict) or set(member) != {
            "item_id", "source_revision", "scope", "depends_on", "cost_units"
        }:
            return False
        item_id = member.get("item_id")
        dependencies = member.get("depends_on")
        if (
            not isinstance(item_id, str) or not item_id.strip()
            or len(item_id) > 128 or item_id in member_ids
            or not isinstance(member.get("source_revision"), str)
            or not SHA256_RE.fullmatch(member["source_revision"])
            or not isinstance(member.get("scope"), str)
            or not member["scope"].strip() or len(member["scope"]) > 256
            or not isinstance(dependencies, list)
            or any(not isinstance(dep, str) or not dep.strip() or len(dep) > 128 for dep in dependencies)
            or item_id in dependencies
            or len(set(dependencies)) != len(dependencies)
        ):
            return False
        try:
            _positive_int(member.get("cost_units"), "cost_units")
        except TrancheError:
            return False
        member_ids.add(item_id)
    external = manifest.get("external_dependencies")
    if not isinstance(external, list):
        return False
    external_ids: set[str] = set()
    for dependency in external:
        if not isinstance(dependency, dict) or set(dependency) != {"item_id", "source_revision"}:
            return False
        item_id = dependency.get("item_id")
        revision = dependency.get("source_revision")
        if (
            not isinstance(item_id, str) or not item_id or item_id in member_ids
            or item_id in external_ids or not isinstance(revision, str)
            or not SHA256_RE.fullmatch(revision)
        ):
            return False
        external_ids.add(item_id)
    limits = manifest["limits"]
    if len(members) > limits["max_items"]:
        return False
    if sum(member["cost_units"] for member in members) > limits["max_cost_units"]:
        return False
    # Every dependency must resolve to an in-manifest member or an exact
    # external snapshot. Internal prerequisites must precede their dependents.
    member_positions = {member["item_id"]: index for index, member in enumerate(members)}
    declared_external = set()
    for member in members:
        for dependency in member["depends_on"]:
            if dependency in member_positions:
                if member_positions[dependency] >= member_positions[member["item_id"]]:
                    return False
            else:
                declared_external.add(dependency)
    if declared_external != external_ids:
        return False
    effects = manifest.get("effects")
    if not isinstance(effects, dict) or set(effects) != FORBIDDEN_EFFECTS:
        return False
    if any(effects.get(effect) is not False for effect in FORBIDDEN_EFFECTS):
        return False
    claimed = manifest.get("manifest_digest")
    if not isinstance(claimed, str) or not SHA256_RE.fullmatch(claimed):
        return False
    payload = {key: value for key, value in manifest.items() if key != "manifest_digest"}
    expected_membership = sha256_hex({
        "members": members, "external_dependencies": external,
    })
    try:
        return (
            sha256_hex(payload) == claimed
            and manifest.get("membership_digest") == expected_membership
            and isinstance(manifest.get("membership_digest"), str)
            and SHA256_RE.fullmatch(manifest["membership_digest"]) is not None
        )
    except (TypeError, ValueError):
        return False


def seal_drift_reasons(
    manifest: dict[str, Any],
    current_work_items: list[dict[str, Any]],
    current_limits: dict[str, Any],
    *,
    current_plan_digest: str,
    current_dependency_snapshots: dict[str, str] | None = None,
) -> list[str]:
    if not validate_seal(manifest):
        return ["seal_invalid_or_tampered"]
    try:
        current = seal_tranche(
            manifest["tranche_id"], current_work_items, current_limits,
            plan_digest=current_plan_digest,
            dependency_snapshots=current_dependency_snapshots,
            algorithm_version=manifest["algorithm_version"],
        )
    except (KeyError, TrancheError):
        return ["current_inputs_invalid"]
    reasons = []
    if current["membership_digest"] != manifest.get("membership_digest"):
        reasons.append("membership_or_source_revision_drift")
    if current["limits"] != manifest.get("limits"):
        reasons.append("limits_drift")
    if current["plan_digest"] != manifest.get("plan_digest"):
        reasons.append("plan_drift")
    if current["manifest_digest"] != manifest.get("manifest_digest") and not reasons:
        reasons.append("manifest_material_drift")
    return reasons


def reconcile_tranche(
    manifest: dict[str, Any],
    events: list[dict[str, Any]],
) -> dict[str, Any]:
    """Project supplied evidence only; no event persistence or execution occurs."""
    if not validate_seal(manifest):
        raise TrancheError("cannot reconcile an invalid or tampered seal")
    if not isinstance(events, list):
        raise TrancheError("events must be a list")
    members = {m["item_id"]: m for m in manifest.get("members", [])}
    latest: dict[str, dict[str, Any]] = {}
    event_ids: dict[str, str] = {}
    errors: list[str] = []
    for position, event in enumerate(events):
        if not isinstance(event, dict):
            errors.append(f"event_{position}:malformed")
            continue
        event_id = event.get("event_id")
        item_id = event.get("item_id")
        if not isinstance(event_id, str) or not event_id:
            errors.append(f"event_{position}:missing_event_id")
            continue
        try:
            digest = sha256_hex(event)
        except (TypeError, ValueError):
            errors.append(f"event_{position}:non_canonical_json")
            continue
        if event_id in event_ids:
            if event_ids[event_id] != digest:
                errors.append(f"duplicate_event_conflict:{event_id}")
                if isinstance(item_id, str) and item_id in members:
                    previous = latest.get(item_id, {})
                    latest[item_id] = {
                        "state": "unknown", "sequence": previous.get("sequence"),
                        "digest": digest,
                    }
            continue
        event_ids[event_id] = digest
        if not isinstance(item_id, str) or item_id not in members:
            errors.append(f"unknown_item:{item_id}")
            continue
        member = members[item_id]
        if event.get("source_revision") != member["source_revision"]:
            errors.append(f"stale_event:{item_id}")
            latest[item_id] = {"state": "stale", "sequence": None, "digest": digest}
            continue
        state = event.get("state")
        sequence = event.get("sequence")
        if not isinstance(state, str) or state not in ITEM_STATES:
            errors.append(f"invalid_state:{item_id}")
            latest[item_id] = {"state": "unknown", "sequence": None, "digest": digest}
            continue
        if isinstance(sequence, bool) or not isinstance(sequence, int) or sequence < 0:
            errors.append(f"invalid_sequence:{item_id}")
            latest[item_id] = {"state": "unknown", "sequence": None, "digest": digest}
            continue
        previous = latest.get(item_id)
        if previous and previous["sequence"] is None:
            errors.append(f"ambiguous_prior_event:{item_id}")
            latest[item_id] = {"state": "unknown", "sequence": None, "digest": digest}
        elif previous and sequence == previous["sequence"] and digest != previous["digest"]:
            errors.append(f"ambiguous_order:{item_id}")
            latest[item_id] = {"state": "unknown", "sequence": sequence, "digest": digest}
        elif previous and sequence < previous["sequence"]:
            errors.append(f"out_of_order_event:{item_id}")
            latest[item_id] = {"state": "unknown", "sequence": sequence, "digest": digest}
        elif not previous or sequence > previous["sequence"]:
            latest[item_id] = {"state": state, "sequence": sequence, "digest": digest}

    per_item = []
    for item_id in sorted(members):
        record = latest.get(item_id)
        per_item.append({
            "item_id": item_id,
            "state": record["state"] if record else "unknown",
            "sequence": record["sequence"] if record else None,
        })
    states = [item["state"] for item in per_item]
    if errors or any(state in TERMINAL_FAILURES for state in states):
        aggregate = "blocked_or_ambiguous"
    elif states and all(state == "completed" for state in states):
        aggregate = "completed"
    elif any(state in {"running", "partial"} for state in states):
        aggregate = "partial"
    elif all(state == "not_applicable" for state in states):
        aggregate = "not_applicable"
    else:
        aggregate = "incomplete"
    return {
        "schema_version": "1.0",
        "tranche_id": manifest["tranche_id"],
        "manifest_digest": manifest["manifest_digest"],
        "aggregate_state": aggregate,
        "items": per_item,
        "errors": sorted(set(errors)),
        "execution_performed": False,
    }
