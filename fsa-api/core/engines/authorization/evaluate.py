#!/usr/bin/env python3
"""FSA consumer deny-by-default authorization evaluator; does not authenticate or execute."""
POLICY_FIELDS = {"policy_id", "version", "default_effect", "rules"}
RULE_FIELDS = {"effect", "subject", "action", "resource", "required_scopes", "required_roles", "mfa_required", "approval_required"}


def _strings(value, field):
    if not isinstance(value, list) or any(not isinstance(x, str) or not x for x in value):
        raise ValueError(f"{field} must be an array of non-empty strings")
    return set(value)


def evaluate_authorization(policy, request):
    if not isinstance(policy, dict) or set(policy) != POLICY_FIELDS:
        raise ValueError("policy must contain exactly policy_id, version, default_effect, and rules")
    if not isinstance(policy["policy_id"], str) or not policy["policy_id"]:
        raise ValueError("policy_id is required")
    if policy["version"] != "1.0.0" or policy["default_effect"] != "deny":
        raise ValueError("only version 1.0.0 with default_effect=deny is supported")
    if not isinstance(policy["rules"], list) or not isinstance(request, dict):
        raise ValueError("rules must be an array and request an object")
    if set(request) != {"identity", "action", "resource", "approval_granted"}:
        raise ValueError("request must contain exactly identity, action, resource, approval_granted")
    identity = request["identity"]
    if not isinstance(identity, dict) or set(identity) != {"authenticated","assurance","principal","scopes","roles","mfa_verified"}:
        raise ValueError("identity assertion fields are incomplete or unknown")
    action, resource = request["action"], request["resource"]
    if not isinstance(action, str) or not action or not isinstance(resource, str) or not resource:
        raise ValueError("action and resource are required")
    if not isinstance(request["approval_granted"], bool):
        raise ValueError("approval_granted must be boolean")
    if identity["authenticated"] is not True or identity["assurance"] != "verified":
        return {"allowed":False,"reason":"identity_not_verified","policy_id":policy["policy_id"]}
    principal = identity["principal"]
    if not isinstance(principal, str) or not principal:
        return {"allowed":False,"reason":"principal_missing","policy_id":policy["policy_id"]}
    scopes, roles = _strings(identity["scopes"],"identity.scopes"), _strings(identity["roles"],"identity.roles")
    if not isinstance(identity["mfa_verified"], bool):
        raise ValueError("identity.mfa_verified must be boolean")
    matched_allow = False
    for rule in policy["rules"]:
        if not isinstance(rule, dict) or set(rule) != RULE_FIELDS:
            raise ValueError("each rule must contain the complete authorization rule shape")
        if rule["effect"] not in {"allow","deny"}:
            raise ValueError("rule effect must be allow or deny")
        if not all(isinstance(rule[k],str) and rule[k] for k in ("subject","action","resource")):
            raise ValueError("rule subject, action, and resource must be non-empty strings")
        if not isinstance(rule["mfa_required"],bool) or not isinstance(rule["approval_required"],bool):
            raise ValueError("rule requirement flags must be boolean")
        required_scopes = _strings(rule["required_scopes"],"rule.required_scopes")
        required_roles = _strings(rule["required_roles"],"rule.required_roles")
        if not (rule["subject"] in {principal,"*"} and rule["action"] in {action,"*"} and rule["resource"] in {resource,"*"}):
            continue
        if rule["effect"] == "deny":
            return {"allowed":False,"reason":"explicit_deny","policy_id":policy["policy_id"]}
        if not required_scopes.issubset(scopes) or not required_roles.issubset(roles):
            continue
        if rule["mfa_required"] and not identity["mfa_verified"]:
            continue
        if rule["approval_required"] and not request["approval_granted"]:
            continue
        matched_allow = True
    return {"allowed":matched_allow,"reason":"explicit_allow" if matched_allow else "default_deny","policy_id":policy["policy_id"]}
