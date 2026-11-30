"""Pure policy evaluator. It never performs provider or filesystem operations.

Policy rules intentionally use exact-match selectors in this first contract.
Wildcard and inherited scope semantics are not implemented: unknown selectors
fail closed rather than broadening authority.
"""
from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from typing import Any, Mapping

SCHEMA_VERSION = 1


def _canonical(value: Any) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def policy_digest(bundle: Mapping[str, Any]) -> str:
    """Return a stable SHA-256 digest for a policy bundle."""
    return "sha256:" + hashlib.sha256(_canonical(bundle)).hexdigest()


def _time(value: str) -> datetime:
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        raise ValueError("timestamps must include a timezone")
    return parsed.astimezone(timezone.utc)


def _matches(rule: Mapping[str, Any], request: Mapping[str, Any]) -> bool:
    selectors = rule.get("match")
    if not isinstance(selectors, dict) or not selectors:
        return False
    # Exact equality only. No implicit wildcard, prefix, or parent inheritance.
    return all(key in request and request[key] == value for key, value in selectors.items())


def evaluate_policy(bundle: Mapping[str, Any], request: Mapping[str, Any], *, now: str) -> dict[str, Any]:
    """Evaluate a versioned bundle against an immutable request snapshot.

    Result effects are ALLOW/DENY. REQUIRE/CONSTRAIN/OBSERVE are represented as
    obligations, constraints and observe_only metadata, not competing effects.
    """
    timestamp = _time(now)
    digest = policy_digest(bundle)
    reasons: list[str] = []
    matched: list[str] = []
    obligations: list[str] = []
    constraints: list[dict[str, Any]] = []
    observe_only = False

    if bundle.get("schema_version") != SCHEMA_VERSION or not isinstance(bundle.get("rules"), list):
        return {"allowed": False, "effect": "DENY", "reason_codes": ["INVALID_POLICY_SCHEMA"],
                "matched_rule_ids": [], "policy_revision": bundle.get("revision"),
                "policy_digest": digest, "obligations": [], "constraints": [], "observe_only": False}

    if not isinstance(request, dict) or not request.get("action") or not request.get("plan_digest") or not request.get("operation_id"):
        return {"allowed": False, "effect": "DENY", "reason_codes": ["INCOMPLETE_REQUEST_BINDING"],
                "matched_rule_ids": [], "policy_revision": bundle.get("revision"),
                "policy_digest": digest, "obligations": [], "constraints": [], "observe_only": False}

    # Mandatory deferrals are supplied by the owning control plane and cannot be
    # overridden by ordinary policy rules.
    deferrals = bundle.get("mandatory_deferrals", [])
    if not isinstance(deferrals, list):
        deferrals = ["INVALID_MANDATORY_DEFERRAL_DATA"]
    for item in deferrals:
        if isinstance(item, dict) and _matches(item, request):
            return {"allowed": False, "effect": "DENY", "reason_codes": ["MANDATORY_DEFERRAL"],
                    "matched_rule_ids": [str(item.get("id", "mandatory-deferral"))],
                    "policy_revision": bundle.get("revision"), "policy_digest": digest,
                    "obligations": [], "constraints": [], "observe_only": False}

    denies: list[str] = []
    allows: list[Mapping[str, Any]] = []
    for rule in bundle["rules"]:
        if not isinstance(rule, dict) or not isinstance(rule.get("id"), str):
            continue
        if not _matches(rule, request):
            continue
        try:
            if rule.get("not_before") and timestamp < _time(rule["not_before"]):
                continue
            if rule.get("expires_at") and timestamp >= _time(rule["expires_at"]):
                continue
        except (TypeError, ValueError):
            denies.append(rule["id"])
            reasons.append("INVALID_RULE_TIME_BOUND")
            continue
        matched.append(rule["id"])
        if rule.get("effect") == "deny":
            denies.append(rule["id"])
        elif rule.get("effect") == "allow":
            allows.append(rule)
        else:
            denies.append(rule["id"])
            reasons.append("UNKNOWN_RULE_EFFECT")

    for rule in allows:
        obligations.extend(x for x in rule.get("obligations", []) if isinstance(x, str))
        constraints.extend(x for x in rule.get("constraints", []) if isinstance(x, dict))
        observe_only = observe_only or rule.get("observe_only") is True

    denied = bool(denies)
    allowed = bool(allows) and not denied
    if denied:
        reasons.append("EXPLICIT_DENY_OVERRIDES_ALLOW")
    elif not allows:
        reasons.append("NO_MATCHING_ALLOW_DEFAULT_DENY")
    else:
        reasons.append("MATCHED_EXPLICIT_ALLOW")
    return {"allowed": allowed, "effect": "ALLOW" if allowed else "DENY",
            "reason_codes": list(dict.fromkeys(reasons)), "matched_rule_ids": sorted(set(matched)),
            "policy_revision": bundle.get("revision"), "policy_digest": digest,
            "obligations": sorted(set(obligations)), "constraints": constraints,
            "observe_only": observe_only, "request_binding": {
                "action": request.get("action"), "plan_digest": request.get("plan_digest"),
                "operation_id": request.get("operation_id")}}
