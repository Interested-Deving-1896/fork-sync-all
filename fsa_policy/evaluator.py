"""Pure policy evaluator; no provider or filesystem side effects.

Exact-match only. This reports policy eligibility, not final platform
authorization. The Global Authorization Gate remains the sole authority.
"""
from __future__ import annotations
import hashlib, json
from datetime import datetime, timezone
from typing import Any, Mapping, Sequence

SCHEMA_VERSION = 1
READ_ONLY_ACTIONS = frozenset({"read", "discover", "fetch", "inspect", "explain", "simulate", "list", "status"})

def _canonical(value: Any) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")

def policy_digest(bundle: Mapping[str, Any]) -> str:
    return "sha256:" + hashlib.sha256(_canonical(bundle)).hexdigest()

def _time(value: str) -> datetime:
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        raise ValueError("timestamps must include a timezone")
    return parsed.astimezone(timezone.utc)

def _matches(rule: Mapping[str, Any], request: Mapping[str, Any]) -> bool:
    selectors = rule.get("match")
    return isinstance(selectors, dict) and bool(selectors) and all(
        key in request and request[key] == value for key, value in selectors.items()
    )

def _denied(reason: str, bundle: Mapping[str, Any], *, matched: Sequence[str] = ()) -> dict[str, Any]:
    return {"allowed": False, "eligible": False, "effect": "DENY", "reason_codes": [reason],
            "matched_rule_ids": list(matched), "policy_revision": bundle.get("revision"),
            "policy_digest": policy_digest(bundle), "obligations": [], "constraints": [], "observe_only": False}

def evaluate_policy(bundle: Mapping[str, Any], request: Mapping[str, Any], *, now: str,
                    mandatory_deferrals: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """Evaluate a bundle; mandatory_deferrals must be trusted control-plane input.

    eligible means an allow rule matched. allowed remains false while extra
    proof is required. Neither field replaces the Global Authorization Gate.
    """
    try:
        timestamp = _time(now)
    except (TypeError, ValueError):
        return _denied("INVALID_EVALUATION_TIME", bundle)
    if bundle.get("schema_version") != SCHEMA_VERSION or not isinstance(bundle.get("rules"), list):
        return _denied("INVALID_POLICY_SCHEMA", bundle)
    if "mandatory_deferrals" in bundle:
        return _denied("UNTRUSTED_POLICY_DEFERRALS_FIELD", bundle)
    if not isinstance(request, Mapping) or not request.get("action") or not request.get("plan_digest") or not request.get("operation_id"):
        return _denied("INCOMPLETE_REQUEST_BINDING", bundle)
    if not isinstance(mandatory_deferrals, Sequence) or isinstance(mandatory_deferrals, (str, bytes)):
        return _denied("INVALID_TRUSTED_DEFERRAL_DATA", bundle)

    seen_ids: set[str] = set()
    for rule in bundle["rules"]:
        if not isinstance(rule, dict):
            return _denied("INVALID_POLICY_RULE", bundle)
        rule_id = rule.get("id")
        if not isinstance(rule_id, str) or not rule_id or rule_id in seen_ids:
            return _denied("INVALID_OR_DUPLICATE_RULE_ID", bundle)
        seen_ids.add(rule_id)
        if rule.get("effect") not in {"allow", "deny"}:
            return _denied("UNKNOWN_RULE_EFFECT", bundle)
        if not isinstance(rule.get("match"), dict) or not rule["match"]:
            return _denied("INVALID_RULE_MATCH", bundle)
        if "obligations" in rule and (not isinstance(rule["obligations"], list) or any(not isinstance(x, str) or not x for x in rule["obligations"])):
            return _denied("INVALID_RULE_OBLIGATIONS", bundle)
        if "constraints" in rule and (not isinstance(rule["constraints"], list) or any(not isinstance(x, dict) for x in rule["constraints"])):
            return _denied("INVALID_RULE_CONSTRAINTS", bundle)
        if "observe_only" in rule and not isinstance(rule["observe_only"], bool):
            return _denied("INVALID_OBSERVE_ONLY_FLAG", bundle)
        try:
            if rule.get("not_before"): _time(rule["not_before"])
            if rule.get("expires_at"): _time(rule["expires_at"])
        except (TypeError, ValueError):
            return _denied("INVALID_RULE_TIME_BOUND", bundle)

    for item in mandatory_deferrals:
        if not isinstance(item, Mapping) or not isinstance(item.get("id"), str) or not isinstance(item.get("match"), dict) or not item["match"]:
            return _denied("INVALID_TRUSTED_DEFERRAL_DATA", bundle)
        if _matches(item, request):
            return _denied("MANDATORY_DEFERRAL", bundle, matched=[item["id"]])

    matched, denies, allows = [], [], []
    for rule in bundle["rules"]:
        if not _matches(rule, request):
            continue
        if rule.get("not_before") and timestamp < _time(rule["not_before"]):
            continue
        if rule.get("expires_at") and timestamp >= _time(rule["expires_at"]):
            continue
        matched.append(rule["id"])
        (denies if rule["effect"] == "deny" else allows).append(rule)

    obligations = sorted({x for rule in allows for x in rule.get("obligations", [])})
    constraints = [x for rule in allows for x in rule.get("constraints", [])]
    observe_only = any(rule.get("observe_only") is True for rule in allows)
    eligible = bool(allows) and not denies
    reasons = (["EXPLICIT_DENY_OVERRIDES_ALLOW"] if denies else
               ["NO_MATCHING_ALLOW_DEFAULT_DENY"] if not allows else ["MATCHED_EXPLICIT_ALLOW"])
    observe_write_block = observe_only and request.get("action") not in READ_ONLY_ACTIONS
    if observe_write_block: reasons.append("OBSERVE_ONLY_BLOCKS_NON_READ_ACTION")
    if obligations: reasons.append("UNSATISFIED_OBLIGATIONS")
    if constraints: reasons.append("UNVERIFIED_CONSTRAINTS")
    allowed = eligible and not observe_write_block and not obligations and not constraints
    return {"allowed": allowed, "eligible": eligible, "effect": "ALLOW" if allowed else "DENY",
            "reason_codes": list(dict.fromkeys(reasons)), "matched_rule_ids": sorted(set(matched)),
            "policy_revision": bundle.get("revision"), "policy_digest": policy_digest(bundle),
            "obligations": obligations, "constraints": constraints, "observe_only": observe_only,
            "request_binding": {"action": request.get("action"), "plan_digest": request.get("plan_digest"),
                                "operation_id": request.get("operation_id")}}
