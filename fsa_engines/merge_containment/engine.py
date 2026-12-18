"""Deterministic, offline-only merge-containment assessment.

This module deliberately has no provider clients, credentials, network calls,
workflow dispatchers, or mutation executors. It classifies evidence supplied by
an independent read-only collector; it never treats a plan as authorization.
"""
from __future__ import annotations

import hashlib
import json
import re
from datetime import datetime, timezone
from typing import Any

SCHEMA_VERSION = 1
ROUTE_CLASSES = {
    "pr_merge", "native_auto_merge", "merge_queue", "pr_branch_update",
    "rebase", "direct_ref_update", "force_ref_update", "mirror_or_import",
    "tag_mutation", "release_mutation", "dispatch_orchestration", "unknown",
}
MUTATING_CLASSES = ROUTE_CLASSES - {"dispatch_orchestration", "unknown"}
BLOCKED_STATES = {"blocked", "inert", "read_only", "proposal_only"}
KNOWN_EVIDENCE = {"verified", "observed", "incomplete", "stale", "unknown"}
ALLOWED_ROUTE_FIELDS = {
    "route_id", "provider", "repository", "operation", "entrypoints", "callers",
    "writer_inventory_complete", "alternate_paths_accounted",
    "permissions_complete", "credential_class", "observed_state",
    "evidence_state", "source_revision", "observed_at",
    "evidence_expires_at", "target_ref", "authorization_ref",
}


def _canonical(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def _id(prefix: str, value: Any) -> str:
    return prefix + "-" + hashlib.sha256(_canonical(value).encode("utf-8")).hexdigest()[:16]


def _parse_timestamp(value: Any) -> datetime | None:
    """Parse an ISO-8601 timestamp only when it carries an explicit UTC offset."""
    if not isinstance(value, str) or not value:
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        return None
    return parsed


def _is_immutable_revision(value: Any) -> bool:
    """Accept only full Git object IDs, never branch names or abbreviated SHAs."""
    return isinstance(value, str) and re.fullmatch(
        r"(?:[0-9a-fA-F]{40}|[0-9a-fA-F]{64})", value
    ) is not None


def classify_route(route: dict[str, Any]) -> str:
    """Return a stable route class; unsupported or ambiguous input is unknown."""
    if not isinstance(route, dict):
        return "unknown"
    operation = route.get("operation")
    if not isinstance(operation, str) or operation not in ROUTE_CLASSES or operation == "unknown":
        return "unknown"
    if operation == "dispatch_orchestration":
        return operation
    # A provider action can be a distinct class even when its state is disabled.
    return operation


def assess(route: dict[str, Any], *, now: str | None = None) -> dict[str, Any]:
    """Assess one route fail-closed; timestamps must be RFC3339 UTC/offset values."""
    if not isinstance(route, dict):
        route = {}
    route_class = classify_route(route)
    reasons: list[str] = []
    required = ("route_id", "provider", "operation", "entrypoints", "callers",
                "evidence_state", "observed_state", "writer_inventory_complete",
                "alternate_paths_accounted", "permissions_complete",
                "credential_class", "source_revision", "observed_at",
                "evidence_expires_at")
    missing = [key for key in required if key not in route]
    if missing:
        reasons.append("missing_fields:" + ",".join(missing))
    unknown_fields = sorted(repr(key) for key in route if key not in ALLOWED_ROUTE_FIELDS)
    if unknown_fields:
        reasons.append("unsupported_fields:" + ",".join(unknown_fields))
    if not isinstance(route.get("route_id"), str) or not route.get("route_id", "").strip():
        reasons.append("route_id_invalid")
    if not isinstance(route.get("provider"), str) or route.get("provider") not in {"github", "gitlab", "other"}:
        reasons.append("provider_unknown_or_invalid")
    evidence_state = route.get("evidence_state")
    if not isinstance(evidence_state, str) or evidence_state not in KNOWN_EVIDENCE:
        reasons.append("unrecognized_evidence_state")
    elif evidence_state != "verified":
        reasons.append("evidence_not_verified")
    for field in ("entrypoints", "callers"):
        value = route.get(field)
        if field in route and (not isinstance(value, list)
                               or any(not isinstance(item, str) or not item.strip()
                                      for item in value)):
            reasons.append(field + "_invalid")
        if field == "entrypoints" and isinstance(value, list) and not value:
            reasons.append("entrypoints_empty")
    for field in ("repository", "target_ref", "authorization_ref"):
        value = route.get(field)
        if field in route and value is not None and not isinstance(value, str):
            reasons.append(field + "_invalid")
    if route_class == "unknown":
        reasons.append("unknown_or_unsupported_operation")
    if route.get("writer_inventory_complete") is not True:
        reasons.append("writer_inventory_not_complete")
    if route.get("alternate_paths_accounted") is not True:
        reasons.append("alternate_paths_not_accounted")
    if route.get("permissions_complete") is not True:
        reasons.append("effective_permissions_not_complete")
    credential_class = route.get("credential_class")
    if (not isinstance(credential_class, str) or not credential_class.strip()
            or credential_class == "unknown"):
        reasons.append("credential_class_unknown")
    source_revision = route.get("source_revision")
    if source_revision is None:
        reasons.append("source_revision_missing")
    elif not _is_immutable_revision(source_revision):
        reasons.append("source_revision_invalid")
    if route.get("observed_at") is None:
        reasons.append("observation_time_missing")
    observed = _parse_timestamp(route.get("observed_at"))
    if route.get("observed_at") is not None and observed is None:
        reasons.append("observation_time_invalid")

    expires = route.get("evidence_expires_at")
    current = (_parse_timestamp(now) if now is not None
               else datetime.now(timezone.utc))
    if now is not None and current is None:
        reasons.append("assessment_time_invalid")
    if observed is not None and current is not None and observed > current:
        reasons.append("observation_time_in_future")
    if expires is None:
        reasons.append("evidence_expiry_missing")
    else:
        expiry = _parse_timestamp(expires)
        if expiry is None:
            reasons.append("evidence_expiry_invalid")
        else:
            if current is not None and expiry <= current:
                reasons.append("evidence_expired")
            if observed is not None and expiry <= observed:
                reasons.append("evidence_expiry_precedes_observation")

    state = route.get("observed_state")
    if not isinstance(state, str) or state not in {
            "blocked", "inert", "read_only", "proposal_only",
            "enabled", "unknown", "not_applicable"}:
        reasons.append("unrecognized_observed_state")
        state = "unknown"

    if reasons:
        disposition = "unknown"
    elif state in BLOCKED_STATES:
        disposition = "contained"
    elif state == "enabled" and route_class in MUTATING_CLASSES:
        disposition = "exposed"
    elif state == "not_applicable" and route_class == "dispatch_orchestration":
        disposition = "not_applicable"
    else:
        disposition = "unknown"
        reasons.append("state_does_not_prove_containment")

    result = {
        "schema_version": SCHEMA_VERSION,
        "route_id": (route.get("route_id") if isinstance(route.get("route_id"), str)
                     and route.get("route_id").strip() else "missing-route-id"),
        "route_class": route_class,
        "provider": (route.get("provider") if isinstance(route.get("provider"), str)
                     and route.get("provider") in {"github", "gitlab", "other"}
                     else "unknown"),
        "disposition": disposition,
        "evidence_state": (route.get("evidence_state")
                           if isinstance(route.get("evidence_state"), str)
                           and route.get("evidence_state") in KNOWN_EVIDENCE else "unknown"),
        "source_revision": (source_revision if _is_immutable_revision(source_revision) else None),
        "observed_at": (route.get("observed_at") if observed is not None else None),
        "reasons": sorted(set(reasons)),
        "mutation_permitted": False,
        "authorization_ref": (route.get("authorization_ref")
                              if isinstance(route.get("authorization_ref"), str) else None),
    }
    result["assessment_id"] = _id("mca", result)
    return result


def plan_containment(route: dict[str, Any], assessment: dict[str, Any]) -> dict[str, Any]:
    """Emit inert recommendations only; never an executable operation."""
    if not isinstance(route, dict):
        route = {}
    if not isinstance(assessment, dict):
        assessment = {}
    disposition = assessment.get("disposition", "unknown")
    if disposition == "exposed":
        recommendation = "propose_route_specific_containment_for_independent_review"
    elif disposition == "contained":
        recommendation = "retain_controls_and_monitor_for_drift"
    elif disposition == "not_applicable":
        recommendation = "no_containment_action_for_this_route_class"
    else:
        recommendation = "collect_missing_or_fresh_evidence_before_any_decision"
    plan = {
        "schema_version": SCHEMA_VERSION,
        "route_id": assessment.get("route_id") if isinstance(assessment.get("route_id"), str) else None,
        "assessment_id": assessment.get("assessment_id") if isinstance(assessment.get("assessment_id"), str) else None,
        "recommendation": recommendation,
        "targets": {
            "provider": route.get("provider") if isinstance(route.get("provider"), str) else None,
            "repository": route.get("repository") if isinstance(route.get("repository"), str) else None,
            "entrypoints": sorted({item for item in route.get("entrypoints", [])
                                   if isinstance(item, str)})
            if isinstance(route.get("entrypoints", []), list) else [],
            "target_ref": route.get("target_ref") if isinstance(route.get("target_ref"), str) else None,
        },
        "preconditions": ["independent_read_only_recollection", "operation_scoped_1011_decision_for_any_future_write"],
        "expected_postcondition": "route_state_reassessed_from_fresh_independent_evidence",
        "executable": False,
        "mutation_permitted": False,
        "authorization_granted": False,
    }
    plan["plan_id"] = _id("mcp", plan)
    return plan


def build_report(routes: list[dict[str, Any]], *, coverage_complete: bool,
                 now: str | None = None) -> dict[str, Any]:
    """Build a deterministic aggregate report; partial coverage can never pass."""
    valid_inventory = isinstance(routes, list)
    coverage_complete = coverage_complete is True and valid_inventory
    assessments = [assess(route, now=now) for route in routes] if valid_inventory else []
    counts = {key: sum(1 for item in assessments if item["disposition"] == key)
              for key in ("contained", "exposed", "unknown", "not_applicable")}
    if not coverage_complete or not assessments or counts["unknown"]:
        assurance = "partial"
    elif counts["exposed"]:
        assurance = "not_contained"
    else:
        assurance = "contained"
    report = {
        "schema_version": SCHEMA_VERSION,
        "coverage_complete": coverage_complete,
        "route_count": len(assessments),
        "counts": counts,
        "assurance": assurance,
        "assessments": assessments,
        "automatic_merging_policy": "disabled",
        "engine_mode": "offline_read_only",
        "registered": False,
        "active": False,
        "provider_writes_available": False,
    }
    report["report_id"] = _id("mcr", report)
    return report
