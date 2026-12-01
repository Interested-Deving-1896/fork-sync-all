#!/usr/bin/env python3
"""Fail-closed, offline evaluator for FSA operating-mode decisions.

This module does not discover provider identity, authorize mutations, dispatch
workflows, or write to providers. It evaluates caller-supplied, provenance-
bearing context and a versioned policy. Global Authorization Gate (#1011)
remains authoritative for mutations.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from typing import Any

SCHEMA_VERSION = 1
NODE_ROLES = {
    "source", "managed_consumer", "mirror", "downstream_fork",
    "autonomous_repository",
}
EXECUTION_MODES = {"audit", "plan", "offline_rehearsal", "live_operation"}
CAPABILITIES = {
    "read_only", "local_execution", "provider_read", "repository_write",
    "workflow_dispatch", "ref_mutation", "mirror_propagation", "release",
    "deployment",
}
MUTATING_CAPABILITIES = {
    "repository_write", "workflow_dispatch", "ref_mutation",
    "mirror_propagation", "release", "deployment",
}
DECISIONS = {"allow", "deny", "hold"}
TRUST_STATES = {"verified", "unverified", "stale", "conflicting", "missing"}


def _canonical_digest(value: Any) -> str:
    encoded = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


def _dimension(context: dict[str, Any], name: str, allowed: set[str]) -> tuple[str | None, str | None]:
    item = context.get(name)
    if not isinstance(item, dict):
        return None, f"missing_{name}"
    value = item.get("value")
    trust = item.get("trust")
    source = item.get("source")
    if not isinstance(value, str) or value not in allowed:
        return None, f"unknown_{name}"
    if trust not in TRUST_STATES or not isinstance(source, str) or not source.strip():
        return None, f"invalid_{name}_provenance"
    if trust != "verified":
        return None, f"{trust}_{name}"
    return value, None


def _authorization_check(
    authorization: Any, operation: dict[str, Any]
) -> tuple[str, str | None]:
    if not isinstance(authorization, dict):
        return "hold", "global_authorization_missing"
    if authorization.get("authority") != "global-authorization-gate":
        return "hold", "untrusted_authorization_authority"
    if authorization.get("trust") != "verified":
        return "hold", "global_authorization_unverified"
    decision = authorization.get("decision")
    if decision == "deny":
        return "deny", "global_authorization_denied"
    if decision != "allow":
        return "hold", "global_authorization_not_approved"
    bindings = {
        "operation_id": operation.get("operation_id"),
        "repository": operation.get("repository"),
        "capability": operation.get("capability"),
    }
    for key, expected in bindings.items():
        if authorization.get(key) != expected:
            return "hold", f"authorization_binding_mismatch_{key}"
    if operation.get("target_ref") is not None:
        if authorization.get("target_ref") != operation.get("target_ref"):
            return "hold", "authorization_binding_mismatch_target_ref"
    return "allow", None


def evaluate(request: dict[str, Any]) -> dict[str, Any]:
    """Evaluate one operation request; malformed/unknown inputs fail closed."""
    reasons: list[str] = []
    if not isinstance(request, dict) or request.get("schema_version") != SCHEMA_VERSION:
        return {"schema_version": SCHEMA_VERSION, "decision": "hold",
                "reason_codes": ["unsupported_or_missing_request_schema"]}

    operation = request.get("operation")
    context = request.get("context")
    policy = request.get("policy")
    if not isinstance(operation, dict) or not isinstance(context, dict) or not isinstance(policy, dict):
        return {"schema_version": SCHEMA_VERSION, "decision": "hold",
                "reason_codes": ["malformed_request_sections"]}

    operation_id = operation.get("operation_id")
    repository = operation.get("repository")
    capability = operation.get("capability")
    if not all(isinstance(v, str) and v.strip() for v in (operation_id, repository, capability)):
        return {"schema_version": SCHEMA_VERSION, "decision": "hold",
                "reason_codes": ["missing_operation_identity_or_scope"]}
    if capability not in CAPABILITIES:
        return {"schema_version": SCHEMA_VERSION, "decision": "hold",
                "reason_codes": ["unknown_capability"]}

    context_repository, err = _dimension(context, "repository", {repository})
    if err:
        reasons.append(err)
    elif context_repository != repository:
        reasons.append("repository_identity_mismatch")

    role, err = _dimension(context, "node_role", NODE_ROLES)
    if err:
        reasons.append(err)
    mode, err = _dimension(context, "execution_mode", EXECUTION_MODES)
    if err:
        reasons.append(err)

    if policy.get("schema_version") != SCHEMA_VERSION:
        reasons.append("unsupported_policy_schema")
    if not isinstance(policy.get("version"), str) or not policy.get("version"):
        reasons.append("missing_policy_version")
    if policy.get("trust") != "verified" or not isinstance(policy.get("source"), str) or not policy.get("source"):
        reasons.append("untrusted_or_unprovenanced_policy")
    rules = policy.get("rules")
    if not isinstance(rules, dict):
        reasons.append("missing_policy_rules")

    if reasons:
        return {
            "schema_version": SCHEMA_VERSION,
            "operation_id": operation_id,
            "repository": repository,
            "capability": capability,
            "decision": "hold",
            "reason_codes": sorted(set(reasons)),
        }

    mode_rules = rules.get(mode)
    role_rules = policy.get("role_rules")
    role_capabilities = role_rules.get(role) if isinstance(role_rules, dict) else None

    if not isinstance(mode_rules, dict):
        mode_decision = "deny"
        reasons.append("execution_mode_not_in_policy")
    else:
        mode_decision = mode_rules.get(capability, "deny")
        if mode_decision not in {"allow", "deny"}:
            mode_decision = "deny"
            reasons.append("invalid_mode_policy_rule")
        elif capability not in mode_rules:
            reasons.append("capability_not_allowed_by_mode_policy")

    if not isinstance(role_capabilities, dict):
        role_decision = "deny"
        reasons.append("node_role_not_in_policy")
    else:
        role_decision = role_capabilities.get(capability, "deny")
        if role_decision not in {"allow", "deny"}:
            role_decision = "deny"
            reasons.append("invalid_node_role_policy_rule")
        elif capability not in role_capabilities:
            reasons.append("capability_not_allowed_for_node_role")

    if mode_decision == "deny":
        reasons.append("mode_policy_denied")
    if role_decision == "deny":
        reasons.append("node_role_policy_denied")
    policy_decision = "allow" if mode_decision == "allow" and role_decision == "allow" else "deny"

    decision = "deny" if policy_decision == "deny" else "allow"
    if decision == "allow" and capability in MUTATING_CAPABILITIES:
        auth_decision, auth_reason = _authorization_check(context.get("authorization"), operation)
        if auth_reason:
            reasons.append(auth_reason)
        if auth_decision != "allow":
            decision = auth_decision

    policy_digest = _canonical_digest(policy)
    binding = {
        "operation": operation,
        "role": role,
        "execution_mode": mode,
        "policy_digest": policy_digest,
    }
    return {
        "schema_version": SCHEMA_VERSION,
        "operation_id": operation_id,
        "repository": repository,
        "node_role": role,
        "execution_mode": mode,
        "capability": capability,
        "decision": decision,
        "reason_codes": sorted(set(reasons)) or ["policy_and_context_satisfied"],
        "policy_version": policy["version"],
        "policy_digest": policy_digest,
        "operation_binding_digest": _canonical_digest(binding),
        "authorization_authority": (
            "global-authorization-gate"
            if capability in MUTATING_CAPABILITIES and decision == "allow"
            else None
        ),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("request", nargs="?", help="JSON request file; defaults to stdin")
    args = parser.parse_args()
    try:
        if args.request:
            with open(args.request, encoding="utf-8") as stream:
                payload = json.load(stream)
        else:
            payload = json.load(sys.stdin)
        result = evaluate(payload)
    except (OSError, json.JSONDecodeError) as exc:
        result = {"schema_version": SCHEMA_VERSION, "decision": "hold",
                  "reason_codes": ["request_read_or_json_error"], "detail": str(exc)}
    print(json.dumps(result, sort_keys=True, indent=2))
    return 0 if result["decision"] == "allow" else 1


if __name__ == "__main__":
    raise SystemExit(main())
