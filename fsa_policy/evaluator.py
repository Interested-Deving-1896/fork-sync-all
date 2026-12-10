"""Pure, offline Allow & Deny Policy Engine evaluator.

Mandatory inclusion/exclusion controls are a specialist capability of this
policy evaluator. This module never authorizes an operation or invokes a writer.
"""
from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from typing import Any, Mapping, Sequence

SCHEMA_VERSION = 1
READ_ONLY_ACTIONS = frozenset({"read", "discover", "fetch", "inspect", "explain", "simulate", "list", "status"})


def _canonical(value: Any) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def policy_digest(bundle: Mapping[str, Any]) -> str:
    return "sha256:" + hashlib.sha256(_canonical(bundle)).hexdigest()


def _selection_digest(
    items: Sequence[str], source_revision: str, evidence_ref: str,
    verified_at: str, expires_at: str,
) -> str:
    # Bind selection, source revision, evidence reference, and validity window.
    payload = {
        "complete": True,
        "items": sorted(items),
        "source_revision": source_revision,
        "evidence_ref": evidence_ref,
        "verified_at": verified_at,
        "expires_at": expires_at,
    }
    return "sha256:" + hashlib.sha256(_canonical(payload)).hexdigest()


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
    return {
        "allowed": False,
        "eligible": False,
        "effect": "DENY",
        "reason_codes": [reason],
        "matched_rule_ids": list(matched),
        "policy_revision": bundle.get("revision"),
        "policy_digest": policy_digest(bundle),
        "obligations": [],
        "constraints": [],
        "observe_only": False,
        "mandatory_inclusion_ids": [],
        "mandatory_exclusion_ids": [],
    }


def _valid_mandatory_controls(bundle: Mapping[str, Any]) -> bool:
    seen: set[str] = set()
    for field in ("mandatory_inclusions", "mandatory_exclusions"):
        controls = bundle.get(field, [])
        if not isinstance(controls, list):
            return False
        for control in controls:
            if not isinstance(control, dict):
                return False
            control_id = control.get("id")
            if not isinstance(control_id, str) or not control_id or control_id in seen:
                return False
            seen.add(control_id)
            if not isinstance(control.get("item"), str) or not control["item"]:
                return False
            if not isinstance(control.get("match"), dict) or not control["match"]:
                return False
            if any(
                not isinstance(k, str) or not k
                or not isinstance(v, (str, int, float, bool, type(None)))
                for k, v in control["match"].items()
            ):
                return False
    return True


def _verified_selection_matches(
    request: Mapping[str, Any], verified_selection: Mapping[str, Any] | None,
    now: datetime,
) -> tuple[bool, str, set[str]]:
    selected = request.get("selected_items")
    if not isinstance(selected, list) or any(not isinstance(x, str) or not x for x in selected):
        return False, "MANDATORY_SELECTION_REQUEST_INVALID", set()
    if len(selected) != len(set(selected)):
        return False, "MANDATORY_SELECTION_REQUEST_DUPLICATE_ITEMS", set()
    if not isinstance(verified_selection, Mapping):
        return False, "MANDATORY_SELECTION_EVIDENCE_MISSING", set()
    items = verified_selection.get("items")
    if (
        verified_selection.get("complete") is not True
        or not isinstance(items, list)
        or any(not isinstance(x, str) or not x for x in items)
        or len(items) != len(set(items))
        or set(items) != set(selected)
        or not isinstance(verified_selection.get("source_revision"), str)
        or not verified_selection.get("source_revision")
        or verified_selection.get("source_revision") != request.get("source_revision")
        or not isinstance(verified_selection.get("evidence_ref"), str)
        or not verified_selection.get("evidence_ref")
        or not isinstance(verified_selection.get("verified_at"), str)
        or not isinstance(verified_selection.get("expires_at"), str)
    ):
        return False, "MANDATORY_SELECTION_EVIDENCE_INVALID_OR_MISMATCHED", set()
    try:
        verified_at = _time(verified_selection["verified_at"])
        expires_at = _time(verified_selection["expires_at"])
    except (TypeError, ValueError):
        return False, "MANDATORY_SELECTION_EVIDENCE_INVALID_OR_MISMATCHED", set()
    if verified_at > now or expires_at <= now or expires_at <= verified_at:
        return False, "MANDATORY_SELECTION_EVIDENCE_STALE_OR_NOT_YET_VALID", set()
    if verified_selection.get("digest") != _selection_digest(
        items, verified_selection["source_revision"], verified_selection["evidence_ref"],
        verified_selection["verified_at"], verified_selection["expires_at"]
    ):
        return False, "MANDATORY_SELECTION_EVIDENCE_DIGEST_MISMATCH", set()
    return True, "", set(items)


def evaluate_policy(
    bundle: Mapping[str, Any],
    request: Mapping[str, Any],
    *,
    now: str,
    mandatory_deferrals: Sequence[Mapping[str, Any]],
    verified_selection: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Evaluate policy rules and mandatory selection controls.

    `verified_selection` must come from a separately trusted, read-only
    inventory/evidence verifier. This evaluator checks its binding and digest;
    it does not authenticate evidence, grant authorization, or replace #1011.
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
    if not _valid_mandatory_controls(bundle):
        return _denied("INVALID_OR_DUPLICATE_MANDATORY_CONTROL", bundle)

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
            if rule.get("not_before"):
                _time(rule["not_before"])
            if rule.get("expires_at"):
                _time(rule["expires_at"])
        except (TypeError, ValueError):
            return _denied("INVALID_RULE_TIME_BOUND", bundle)

    if seen_ids.intersection(
        control["id"]
        for field in ("mandatory_inclusions", "mandatory_exclusions")
        for control in bundle.get(field, [])
    ):
        return _denied("DUPLICATE_POLICY_CONTROL_ID", bundle)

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

    applicable_inclusions = [
        control for control in bundle.get("mandatory_inclusions", []) if _matches(control, request)
    ]
    applicable_exclusions = [
        control for control in bundle.get("mandatory_exclusions", []) if _matches(control, request)
    ]
    inclusion_ids = sorted(control["id"] for control in applicable_inclusions)
    exclusion_ids = sorted(control["id"] for control in applicable_exclusions)
    mandatory_reasons: list[str] = []
    selected_items: set[str] = set()

    if applicable_inclusions or applicable_exclusions:
        valid, evidence_reason, selected_items = _verified_selection_matches(request, verified_selection, timestamp)
        if not valid:
            mandatory_reasons.append(evidence_reason)
        else:
            included_items = {control["item"] for control in applicable_inclusions}
            excluded_items = {control["item"] for control in applicable_exclusions}
            if included_items.intersection(excluded_items):
                mandatory_reasons.append("MANDATORY_EXCLUSION_OVERRIDES_INCLUSION")
            if not included_items.issubset(selected_items):
                mandatory_reasons.append("MANDATORY_INCLUSION_MISSING")
            if excluded_items.intersection(selected_items):
                mandatory_reasons.append("MANDATORY_EXCLUSION_PRESENT")

    obligations = sorted({x for rule in allows for x in rule.get("obligations", [])})
    constraints = [x for rule in allows for x in rule.get("constraints", [])]
    observe_only = any(rule.get("observe_only") is True for rule in allows)
    eligible = bool(allows) and not denies
    reasons = (
        ["EXPLICIT_DENY_OVERRIDES_ALLOW"] if denies else
        ["NO_MATCHING_ALLOW_DEFAULT_DENY"] if not allows else
        ["MATCHED_EXPLICIT_ALLOW"]
    )
    observe_write_block = observe_only and request.get("action") not in READ_ONLY_ACTIONS
    if observe_write_block:
        reasons.append("OBSERVE_ONLY_BLOCKS_NON_READ_ACTION")
    if obligations:
        reasons.append("UNSATISFIED_OBLIGATIONS")
    if constraints:
        reasons.append("UNVERIFIED_CONSTRAINTS")
    reasons.extend(mandatory_reasons)
    allowed = eligible and not observe_write_block and not obligations and not constraints and not mandatory_reasons
    return {
        "allowed": allowed,
        "eligible": eligible,
        "effect": "ALLOW" if allowed else "DENY",
        "reason_codes": list(dict.fromkeys(reasons)),
        "matched_rule_ids": sorted(set(matched)),
        "policy_revision": bundle.get("revision"),
        "policy_digest": policy_digest(bundle),
        "obligations": obligations,
        "constraints": constraints,
        "observe_only": observe_only,
        "mandatory_inclusion_ids": inclusion_ids,
        "mandatory_exclusion_ids": exclusion_ids,
        "verified_selection_digest": (
            verified_selection.get("digest")
            if isinstance(verified_selection, Mapping) and (applicable_inclusions or applicable_exclusions)
            else None
        ),
        "request_binding": {
            "action": request.get("action"),
            "plan_digest": request.get("plan_digest"),
            "operation_id": request.get("operation_id"),
            "source_revision": request.get("source_revision"),
        },
    }
