#!/usr/bin/env python3
"""FSA consumer endpoint descriptor validator; never registers or dispatches routes."""
import re

IDENT = re.compile(r"^[a-z][a-z0-9-]{1,62}$")
VERSION = re.compile(r"^[0-9]+\.[0-9]+\.[0-9]+$")
PARAM = re.compile(r"^\{[a-z][a-z0-9_]{0,62}\}$")
METHODS = {"GET", "HEAD", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"}
STATES = {"draft", "active", "deprecated", "disabled"}
EXPOSURES = {"internal", "partner", "public"}
FIELDS = {"endpoint_id", "version", "method", "path", "state", "exposure", "auth"}


def validate_endpoint(endpoint):
    if not isinstance(endpoint, dict):
        raise ValueError("endpoint must be an object")
    unknown, missing = set(endpoint) - FIELDS, FIELDS - set(endpoint)
    if unknown or missing:
        raise ValueError(f"endpoint fields invalid; unknown={sorted(unknown)}, missing={sorted(missing)}")
    endpoint_id, version, method = endpoint["endpoint_id"], endpoint["version"], endpoint["method"]
    path, state, exposure, auth = endpoint["path"], endpoint["state"], endpoint["exposure"], endpoint["auth"]
    if not isinstance(endpoint_id, str) or not IDENT.fullmatch(endpoint_id):
        raise ValueError("endpoint_id must be a stable lowercase identifier")
    if not isinstance(version, str) or not VERSION.fullmatch(version):
        raise ValueError("version must be semantic major.minor.patch")
    if not isinstance(method, str) or method not in METHODS:
        raise ValueError("method must be an allowed uppercase HTTP method")
    if not isinstance(path, str) or not path.startswith("/") or path.startswith("//"):
        raise ValueError("path must be an absolute local route path")
    if any(token in path for token in ("?", "#", "\\", "%", "//")):
        raise ValueError("path must not contain query, fragment, encoding, backslash, or duplicate separators")
    for segment in path.split("/")[1:]:
        if not segment or segment in {".", ".."}:
            raise ValueError("path contains an empty or traversal segment")
        if "{" in segment or "}" in segment:
            if not PARAM.fullmatch(segment):
                raise ValueError("path parameters must use a single {lowercase_name} segment")
        elif not re.fullmatch(r"[A-Za-z0-9._~-]+", segment):
            raise ValueError("path contains an unsupported segment")
    if state not in STATES or exposure not in EXPOSURES:
        raise ValueError("state or exposure is not recognized")
    if not isinstance(auth, dict) or set(auth) != {"required", "policy_ref"}:
        raise ValueError("auth must contain exactly required and policy_ref")
    if not isinstance(auth["required"], bool):
        raise ValueError("auth.required must be boolean")
    policy_ref = auth["policy_ref"]
    if policy_ref is not None and (not isinstance(policy_ref, str) or not IDENT.fullmatch(policy_ref)):
        raise ValueError("auth.policy_ref must be a stable identifier or null")
    if state == "active" and (auth["required"] is not True or policy_ref is None):
        raise ValueError("active endpoints require explicit authentication and an authorization policy reference")
    if auth["required"] and policy_ref is None:
        raise ValueError("authenticated endpoints require an authorization policy reference")
    return {"schema_version":"1.0.0","endpoint_id":endpoint_id,"version":version,"method":method,
            "path":path,"state":state,"exposure":exposure,
            "auth":{"required":auth["required"],"policy_ref":policy_ref},"dispatch_enabled":False}


def normalize_endpoint_catalog(endpoints):
    if not isinstance(endpoints, list):
        raise ValueError("endpoints must be an array")
    normalized = [validate_endpoint(item) for item in endpoints]
    keys = [(x["endpoint_id"], x["version"], x["method"], x["path"]) for x in normalized]
    if len(keys) != len(set(keys)):
        raise ValueError("duplicate endpoint descriptor")
    return {"schema_version":"1.0.0","endpoints":sorted(normalized,key=lambda x:(x["endpoint_id"],x["version"],x["method"],x["path"]))}
