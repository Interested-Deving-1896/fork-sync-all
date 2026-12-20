#!/usr/bin/env python3
"""Offline, deterministic planner for pinned-element interactions."""
from __future__ import annotations

import hashlib
import json
import re
from typing import Any, Iterable

SCHEMA_VERSION = 1
EVENT_TYPES = {
    "discovered", "proposed", "approved", "verified", "verification_refreshed",
    "changed", "drifted", "unavailable", "revoked", "untrusted",
    "superseded", "deprecated", "consumer_incompatible",
}
INTERACTIONS = {
    "documentation_audit", "source_readme_impact", "provenance_revalidation",
    "compatibility_requalification", "security_review", "notification_proposal",
    "validation_report",
}
SAFE_REVIEW = {
    "documentation_audit", "source_readme_impact", "provenance_revalidation",
    "security_review", "validation_report",
}
PIN_STATES = {"verified", "unverified", "stale", "revoked", "untrusted", "unknown"}
PROVIDERS = {"github", "gitlab", "gitea", "forgejo", "codeberg", "generic"}
SHA_RE = re.compile(r"^(?:[0-9a-fA-F]{40}|[0-9a-fA-F]{64}|sha256:[0-9a-fA-F]{64})$")
HEX64_RE = re.compile(r"^[0-9a-fA-F]{64}$")


class InteractionError(ValueError):
    """Invalid or unsafe interaction input."""


def _canonical(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def _digest(value: Any) -> str:
    return hashlib.sha256(_canonical(value).encode("utf-8")).hexdigest()


def _text(value: Any, field: str) -> None:
    if not isinstance(value, str) or not value or value.strip() != value:
        raise InteractionError(f"{field} must be a non-empty, already-trimmed string")
    if any(ord(ch) < 32 for ch in value):
        raise InteractionError(f"{field} contains a control character")


def _keys(obj: dict[str, Any], allowed: set[str], required: set[str], field: str) -> None:
    missing, extra = required - obj.keys(), obj.keys() - allowed
    if missing:
        raise InteractionError(f"{field} missing required fields: {', '.join(sorted(missing))}")
    if extra:
        raise InteractionError(f"{field} has unsupported fields: {', '.join(sorted(extra))}")


def _validate_event(event: Any) -> tuple[dict[str, Any], dict[str, Any]]:
    if not isinstance(event, dict):
        raise InteractionError("event must be an object")
    allowed = {"schema_version", "event_id", "event_type", "idempotency_key", "operation_id",
               "correlation_id", "causation_id", "previous_pin_id", "approval_ref", "pin"}
    required = {"schema_version", "event_id", "event_type", "idempotency_key", "operation_id", "pin"}
    _keys(event, allowed, required, "event")
    if type(event["schema_version"]) is not int or event["schema_version"] != SCHEMA_VERSION:
        raise InteractionError("unsupported event schema_version")
    for field in ("event_id", "event_type", "idempotency_key", "operation_id"):
        _text(event[field], f"event.{field}")
    if event["event_type"] not in EVENT_TYPES:
        raise InteractionError(f"unsupported event_type: {event['event_type']!r}")
    for field in ("correlation_id", "causation_id", "previous_pin_id", "approval_ref"):
        if field in event:
            _text(event[field], f"event.{field}")
    pin = event["pin"]
    if not isinstance(pin, dict):
        raise InteractionError("event.pin must be an object")
    fields = {"pin_id", "pin_kind", "provider", "instance", "resource_id", "immutable_identity",
              "source_revision", "evidence_digest", "verification_state", "lifecycle_state"}
    _keys(pin, fields, fields, "event.pin")
    for field in fields:
        _text(pin[field], f"event.pin.{field}")
    if pin["provider"] not in PROVIDERS:
        raise InteractionError("event.pin.provider is unsupported")
    if not SHA_RE.fullmatch(pin["source_revision"]):
        raise InteractionError("event.pin.source_revision must be an immutable SHA or sha256 digest")
    if not HEX64_RE.fullmatch(pin["evidence_digest"]):
        raise InteractionError("event.pin.evidence_digest must be a 64-character SHA-256 hex digest")
    if pin["verification_state"] not in PIN_STATES:
        raise InteractionError("event.pin.verification_state is unsupported")
    if pin["lifecycle_state"] not in {"active", "superseded", "deprecated", "revoked"}:
        raise InteractionError("event.pin.lifecycle_state is unsupported")
    if event["event_type"] == "approved" and "approval_ref" not in event:
        raise InteractionError("approved events require an approval_ref; it is evidence only, not authorization")
    if event["event_type"] in {"verified", "verification_refreshed"} and pin["verification_state"] != "verified":
        raise InteractionError("verified events require verification_state=verified")
    if event["event_type"] == "revoked" and pin["verification_state"] not in {"revoked", "untrusted"}:
        raise InteractionError("revoked events require a revoked or untrusted pin state")
    return event, pin


def _topological_order(consumers: list[dict[str, Any]]) -> list[str]:
    by_id = {item["consumer_id"]: item for item in consumers}
    indegree = {key: 0 for key in by_id}
    children = {key: [] for key in by_id}
    for item in consumers:
        for dep in item["depends_on"]:
            if dep not in by_id:
                raise InteractionError(f"consumer {item['consumer_id']!r} depends on unknown consumer {dep!r}")
            indegree[item["consumer_id"]] += 1
            children[dep].append(item["consumer_id"])
    ready = sorted(key for key, degree in indegree.items() if degree == 0)
    ordered = []
    while ready:
        current = ready.pop(0)
        ordered.append(current)
        for child in sorted(children[current]):
            indegree[child] -= 1
            if indegree[child] == 0:
                ready.append(child)
                ready.sort()
    if len(ordered) != len(by_id):
        raise InteractionError(f"consumer dependency cycle detected: {', '.join(sorted(k for k,v in indegree.items() if v))}")
    return ordered


def _validate_consumers(consumers: Any, max_fanout: int) -> tuple[list[dict[str, Any]], list[str]]:
    if not isinstance(consumers, list):
        raise InteractionError("consumers must be an array")
    if not isinstance(max_fanout, int) or isinstance(max_fanout, bool) or max_fanout < 1:
        raise InteractionError("max_fanout must be a positive integer")
    if len(consumers) > max_fanout:
        raise InteractionError(f"consumer fan-out {len(consumers)} exceeds limit {max_fanout}")
    normalized, seen = [], set()
    for index, item in enumerate(consumers):
        field = f"consumers[{index}]"
        if not isinstance(item, dict):
            raise InteractionError(f"{field} must be an object")
        required = {"consumer_id", "engine_id", "interaction", "subscribes_to", "depends_on", "supported"}
        _keys(item, required, required, field)
        for name in ("consumer_id", "engine_id", "interaction"):
            _text(item[name], f"{field}.{name}")
        if item["consumer_id"] in seen:
            raise InteractionError(f"duplicate consumer_id {item['consumer_id']!r}")
        seen.add(item["consumer_id"])
        if item["interaction"] not in INTERACTIONS:
            raise InteractionError(f"{field}.interaction is unsupported")
        if not isinstance(item["supported"], bool):
            raise InteractionError(f"{field}.supported must be boolean")
        for name, allowed in (("subscribes_to", EVENT_TYPES), ("depends_on", None)):
            values = item[name]
            if not isinstance(values, list):
                raise InteractionError(f"{field}.{name} must be an array")
            for value in values:
                _text(value, f"{field}.{name} item")
            if len(values) != len(set(values)) or (allowed is not None and not set(values) <= allowed):
                raise InteractionError(f"{field}.{name} contains duplicates or unsupported values")
        normalized.append({**item, "subscribes_to": sorted(item["subscribes_to"]),
                           "depends_on": sorted(item["depends_on"])})
    return normalized, _topological_order(normalized)


def plan_interactions(event: dict[str, Any], consumers: list[dict[str, Any]], *,
                      seen_event_ids: Iterable[str] = (), seen_idempotency_keys: Iterable[str] = (),
                      max_fanout: int = 64) -> dict[str, Any]:
    """Create a deterministic plan only; never execute any planned interaction."""
    event, pin = _validate_event(event)
    normalized, order = _validate_consumers(consumers, max_fanout)
    if isinstance(seen_event_ids, str) or isinstance(seen_idempotency_keys, str):
        raise InteractionError("seen event/idempotency histories must be collections, not strings")
    seen, seen_keys = set(seen_event_ids), set(seen_idempotency_keys)
    if any(not isinstance(v, str) or not v for v in seen | seen_keys):
        raise InteractionError("seen histories must contain non-empty strings")
    replay = event["event_id"] in seen or event["idempotency_key"] in seen_keys
    causation_ready = event.get("causation_id") is None or event["causation_id"] in seen
    eligible = {c["consumer_id"]: c for c in normalized if event["event_type"] in c["subscribes_to"]}
    untrusted = pin["verification_state"] in {"revoked", "untrusted"} or event["event_type"] in {"revoked", "untrusted"}
    stale = pin["verification_state"] in {"stale", "unknown"} or event["event_type"] in {"drifted", "unavailable"}
    targets = []
    for cid in (key for key in order if key in eligible):
        item = eligible[cid]
        status, reason = "planned", "subscription matched; plan only, no execution"
        if replay:
            status, reason = "duplicate_replay", "event ID or idempotency key already observed"
        elif not causation_ready:
            status, reason = "blocked_causation", "causation_id has not been observed; event is out of order"
        elif not item["supported"]:
            status, reason = "unsupported", "consumer capability is not declared supported"
        elif untrusted and item["interaction"] not in SAFE_REVIEW:
            status, reason = "blocked_untrusted_pin", "revoked/untrusted pin permits review and audit only"
        elif stale and item["interaction"] not in SAFE_REVIEW:
            status, reason = "blocked_stale_pin", "pin evidence is stale, unknown, drifted or unavailable"
        elif any(dep not in eligible for dep in item["depends_on"]):
            status, reason = "blocked_dependency", "a required dependency did not subscribe to this event"
        elif any(t["consumer_id"] in item["depends_on"] and t["status"] != "planned" for t in targets):
            status, reason = "blocked_dependency", "a required dependency is blocked or unsupported"
        targets.append({"consumer_id": cid, "engine_id": item["engine_id"], "interaction": item["interaction"],
                        "depends_on": item["depends_on"], "status": status, "reason": reason})
    impact = {
        "discovered": "validation_only", "proposed": "validation_only",
        "approved": "consumer_requalification", "verified": "consumer_requalification",
        "verification_refreshed": "consumer_requalification", "changed": "documentation_and_consumer_impact",
        "drifted": "integrity_and_staleness_review", "unavailable": "integrity_and_staleness_review",
        "revoked": "security_integrity_review", "untrusted": "security_integrity_review",
        "superseded": "documentation_and_consumer_impact", "deprecated": "documentation_and_consumer_impact",
        "consumer_incompatible": "consumer_compatibility_review",
    }[event["event_type"]]
    plan = {
        "schema_version": SCHEMA_VERSION, "engine": "agnostic-pinned-interaction",
        "execution_mode": "offline_plan_only", "event_id": event["event_id"],
        "event_digest": _digest(event), "event_type": event["event_type"],
        "impact_classification": impact, "operation_id": event["operation_id"],
        "pin_id": pin["pin_id"], "pin_identity_digest": _digest(pin),
        "replay": replay, "causation_ready": causation_ready,
        "authorization_granted": False, "side_effects": [], "targets": targets,
        "summary": {
            "planned": sum(t["status"] == "planned" for t in targets),
            "blocked": sum(t["status"].startswith("blocked_") for t in targets),
            "unsupported": sum(t["status"] == "unsupported" for t in targets),
            "duplicate_replay": sum(t["status"] == "duplicate_replay" for t in targets),
            "blocked_causation": sum(t["status"] == "blocked_causation" for t in targets),
        },
    }
    plan["plan_digest"] = _digest(plan)
    return plan


def assert_plan_is_non_mutating(plan: dict[str, Any]) -> None:
    if not isinstance(plan, dict):
        raise InteractionError("plan must be an object")
    if plan.get("execution_mode") != "offline_plan_only":
        raise InteractionError("plan execution_mode must be offline_plan_only")
    if plan.get("authorization_granted") is not False:
        raise InteractionError("interaction planner cannot grant authorization")
    if plan.get("side_effects") != []:
        raise InteractionError("interaction plan must declare zero side effects")
