#!/usr/bin/env python3
"""Offline, fail-closed planner for agent-to-Git-platform connection sessions.

This module does not contact providers, retrieve credentials, execute Git, or
perform mutations. Provider observations and trusted identity evidence are
supplied by callers and must be verified by their authoritative owners.
"""
from __future__ import annotations

import hashlib
import json
from datetime import datetime, timedelta, timezone
from typing import Any
from urllib.parse import urlsplit

ENGINE_ID = "agnostic-ai-agent-git-platform-connection"
CONTRACT_VERSION = "0.1.0"
ALLOWED_OPERATIONS = frozenset({
    "repository.read",
    "refs.read",
    "commits.read",
    "pull_requests.read",
    "reviews.read",
    "workflows.read",
    "branch.create.plan",
    "commit.create.plan",
    "pull_request.create.plan",
})
ACCEPTED_CAPABILITY_STATES = frozenset({"supported", "read_only"})
FORBIDDEN_SECRET_KEYS = frozenset({
    "token", "access_token", "refresh_token", "password", "secret",
    "private_key", "authorization", "auth_header", "credential_value",
})


class ConnectionError(ValueError):
    """Invalid or unsafe connection request."""


def _canonical(value: Any) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def digest(value: Any) -> str:
    return hashlib.sha256(_canonical(value)).hexdigest()


def _reject_secret_values(value: Any, path: str = "$") -> None:
    if isinstance(value, dict):
        for key, child in value.items():
            normalized = str(key).lower().replace("-", "_")
            if normalized in FORBIDDEN_SECRET_KEYS:
                raise ConnectionError(f"secret-bearing field is forbidden at {path}.{key}")
            _reject_secret_values(child, f"{path}.{key}")
    elif isinstance(value, list):
        for index, child in enumerate(value):
            _reject_secret_values(child, f"{path}[{index}]")


def _parse_time(value: Any, field: str) -> datetime:
    if not isinstance(value, str) or not value:
        raise ConnectionError(f"{field} must be an ISO-8601 timestamp")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ConnectionError(f"{field} must be an ISO-8601 timestamp") from exc
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ConnectionError(f"{field} must include a timezone")
    return parsed.astimezone(timezone.utc)


def _required_text(obj: dict[str, Any], key: str, label: str | None = None) -> str:
    value = obj.get(key)
    if not isinstance(value, str) or not value.strip():
        raise ConnectionError(f"{label or key} must be a non-empty string")
    return value.strip()


def _identity(identity: Any) -> dict[str, str]:
    if not isinstance(identity, dict):
        raise ConnectionError("agent_identity must be an object")
    if identity.get("verified") is not True:
        raise ConnectionError("agent identity is not verified by a trusted identity source")
    return {
        "agent_id": _required_text(identity, "agent_id"),
        "issuer": _required_text(identity, "issuer"),
        "subject": _required_text(identity, "subject"),
        "verified": True,
    }


def _https_origin(value: Any, field: str) -> str:
    """Accept only a credential-free HTTPS origin, never a path or redirect URL."""
    if not isinstance(value, str) or not value or value != value.strip() or "\\" in value:
        raise ConnectionError(f"{field} must be a canonical HTTPS origin")
    try:
        parsed = urlsplit(value)
        hostname = parsed.hostname
        port = parsed.port
    except ValueError as exc:
        raise ConnectionError(f"{field} must be a valid HTTPS origin") from exc
    if (
        parsed.scheme.lower() != "https"
        or not parsed.netloc
        or not hostname
        or parsed.username is not None
        or parsed.password is not None
        or parsed.path not in ("", "/")
        or parsed.query
        or parsed.fragment
    ):
        raise ConnectionError(f"{field} must be an HTTPS origin without credentials, path, query or fragment")
    host = f"[{hostname.lower()}]" if ":" in hostname else hostname.lower()
    return f"https://{host}" + (f":{port}" if port is not None else "")


def _target(target: Any) -> dict[str, str]:
    if not isinstance(target, dict):
        raise ConnectionError("target must be an object")
    provider = _required_text(target, "provider").lower()
    instance = _https_origin(_required_text(target, "instance"), "provider instance")
    repository_id = _required_text(target, "repository_id")
    repository = _required_text(target, "repository")
    return {
        "provider": provider,
        "instance": instance.rstrip("/"),
        "repository_id": repository_id,
        "repository": repository,
    }


def validate_authorization_evidence(
    evidence: Any,
    *,
    agent_id: str,
    target: dict[str, str],
    operations: list[str],
    request_digest: str,
    now: datetime,
) -> str:
    """Validate an externally issued #1011 decision; never creates one."""
    if not isinstance(evidence, dict):
        raise ConnectionError("authorization evidence must be an object")
    if evidence.get("decision") != "allow":
        raise ConnectionError("authorization decision is not allow")
    if evidence.get("agent_id") != agent_id:
        raise ConnectionError("authorization agent identity mismatch")
    if evidence.get("provider") != target["provider"] or evidence.get("instance") != target["instance"]:
        raise ConnectionError("authorization provider target mismatch")
    if evidence.get("repository_id") != target["repository_id"]:
        raise ConnectionError("authorization repository identity mismatch")
    if evidence.get("operations") != sorted(operations):
        raise ConnectionError("authorization operation set mismatch")
    if evidence.get("request_digest") != request_digest:
        raise ConnectionError("authorization request digest mismatch")
    expires = _parse_time(evidence.get("expires_at"), "authorization expires_at")
    if expires <= now:
        raise ConnectionError("authorization evidence is expired")
    reference = _required_text(evidence, "evidence_ref", "authorization evidence_ref")
    return reference


def plan_session(
    request: dict[str, Any],
    capability_snapshot: dict[str, Any],
    *,
    authorization_evidence: dict[str, Any] | None = None,
    now: datetime | None = None,
) -> dict[str, Any]:
    """Validate a request and produce a bounded, non-executable session plan."""
    if not isinstance(request, dict) or not isinstance(capability_snapshot, dict):
        raise ConnectionError("request and capability_snapshot must be objects")
    _reject_secret_values(request)
    _reject_secret_values(capability_snapshot)
    if authorization_evidence is not None:
        _reject_secret_values(authorization_evidence)

    current = now or datetime.now(timezone.utc)
    if current.tzinfo is None or current.utcoffset() is None:
        raise ConnectionError("evaluation time must include a timezone")
    current = current.astimezone(timezone.utc)
    request_id = _required_text(request, "request_id")
    agent = _identity(request.get("agent_identity"))
    target = _target(request.get("target"))

    intent = _required_text(request, "intent")
    if len(intent) > 2000:
        raise ConnectionError("intent exceeds 2000 characters")
    requested = request.get("requested_operations")
    if not isinstance(requested, list) or not requested:
        raise ConnectionError("requested_operations must be a non-empty array")
    if any(not isinstance(op, str) or not op for op in requested):
        raise ConnectionError("requested_operations must contain non-empty strings")
    if len(set(requested)) != len(requested):
        raise ConnectionError("requested_operations contains duplicates")
    unknown = sorted(set(requested) - ALLOWED_OPERATIONS)
    if unknown:
        raise ConnectionError("unsupported or mutation-capable operations requested: " + ", ".join(unknown))
    operations = sorted(requested)

    ttl = request.get("ttl_seconds", 900)
    if not isinstance(ttl, int) or isinstance(ttl, bool) or not 1 <= ttl <= 3600:
        raise ConnectionError("ttl_seconds must be an integer from 1 to 3600")

    snapshot_target = {
        "provider": capability_snapshot.get("provider"),
        "instance": _https_origin(capability_snapshot.get("instance"), "capability snapshot instance"),
        "repository_id": capability_snapshot.get("repository_id"),
    }
    if snapshot_target != {
        "provider": target["provider"],
        "instance": target["instance"],
        "repository_id": target["repository_id"],
    }:
        raise ConnectionError("capability snapshot target does not match requested provider/repository")
    if capability_snapshot.get("complete") is not True:
        raise ConnectionError("provider capability snapshot is incomplete")
    observed = _parse_time(capability_snapshot.get("observed_at"), "capability snapshot observed_at")
    max_age = capability_snapshot.get("max_age_seconds", 300)
    if not isinstance(max_age, int) or isinstance(max_age, bool) or max_age < 1:
        raise ConnectionError("max_age_seconds must be a positive integer")
    age = (current - observed).total_seconds()
    if age < -30 or age > max_age:
        raise ConnectionError("provider capability snapshot is stale or future-dated")

    capabilities = capability_snapshot.get("capabilities")
    if not isinstance(capabilities, dict):
        raise ConnectionError("capabilities must be an object")
    blocked = []
    for operation in operations:
        state = capabilities.get(operation)
        if state not in ACCEPTED_CAPABILITY_STATES:
            blocked.append({"operation": operation, "state": state or "unknown"})
    if blocked:
        raise ConnectionError("requested operations are not verified read-only capabilities: " + json.dumps(blocked, sort_keys=True))

    request_digest = digest({
        "request_id": request_id,
        "agent_identity": agent,
        "target": target,
        "intent": intent,
        "requested_operations": operations,
        "ttl_seconds": ttl,
    })
    authorization_ref = None
    if authorization_evidence is not None:
        authorization_ref = validate_authorization_evidence(
            authorization_evidence,
            agent_id=agent["agent_id"],
            target=target,
            operations=operations,
            request_digest=request_digest,
            now=current,
        )

    expires_at = current + timedelta(seconds=ttl)
    session_core = {
        "contract_version": CONTRACT_VERSION,
        "engine_id": ENGINE_ID,
        "request_id": request_id,
        "agent_identity": agent,
        "target": target,
        "allowed_operations": operations,
        "issued_at": current.isoformat().replace("+00:00", "Z"),
        "expires_at": expires_at.isoformat().replace("+00:00", "Z"),
        "request_digest": request_digest,
        "capability_snapshot_digest": digest(capability_snapshot),
        "authorization_evidence_ref": authorization_ref,
        "execution_enabled": False,
        "mutation_enabled": False,
        "credential_values_included": False,
        "side_effects": "none",
    }
    return {
        "status": "planned",
        "session": session_core,
        "session_digest": digest(session_core),
        "blocked_operations": [],
        "provider_calls": 0,
        "execution_enabled": False,
        "mutation_enabled": False,
    }


def main() -> int:
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("request", help="Path to request JSON")
    parser.add_argument("capabilities", help="Path to provider capability snapshot JSON")
    parser.add_argument("--now", help="Optional timezone-aware ISO-8601 evaluation time")
    args = parser.parse_args()
    try:
        with open(args.request, encoding="utf-8") as stream:
            request = json.load(stream)
        with open(args.capabilities, encoding="utf-8") as stream:
            capabilities = json.load(stream)
        now = _parse_time(args.now, "--now") if args.now else None
        print(json.dumps(plan_session(request, capabilities, now=now), indent=2, sort_keys=True))
        return 0
    except (OSError, json.JSONDecodeError, ConnectionError) as exc:
        print(json.dumps({"status": "blocked", "error": str(exc), "execution_enabled": False, "mutation_enabled": False}, sort_keys=True))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
