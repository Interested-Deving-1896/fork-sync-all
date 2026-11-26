#!/usr/bin/env python3
"""Provider-neutral connectivity state and safe offline proposal reconciliation.

This module is deliberately read-only with respect to providers. It never
executes queued work, resolves credentials, or treats cached data as live.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

CONNECTIVITY_STATES = {"online", "offline", "degraded", "provider_unavailable", "auth_required", "unknown"}
COMPLETENESS_STATES = {"complete", "partial", "unknown"}


def parse_time(value: str) -> datetime:
    if not isinstance(value, str):
        raise ValueError("timestamp must be a string")
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        raise ValueError("timestamps must include a timezone")
    return parsed.astimezone(timezone.utc)


def canonical_digest(value: Any) -> str:
    encoded = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


def cache_state(cache: dict[str, Any] | None, now: datetime) -> dict[str, Any]:
    if cache is None:
        return {"available": False, "freshness": "unavailable", "age_seconds": None,
                "source_revision": None, "completeness": "unknown"}
    if not isinstance(cache, dict):
        raise ValueError("cache must be an object")
    try:
        age = max(0, int((now - parse_time(cache.get("collected_at"))).total_seconds()))
    except (TypeError, ValueError):
        age = None
    max_age = cache.get("max_age_seconds", 3600)
    if type(max_age) is not int or max_age < 0:
        raise ValueError("cache max_age_seconds must be a non-negative integer")
    freshness = "unknown" if age is None else ("fresh" if age <= max_age else "stale")
    completeness = cache.get("completeness", "unknown")
    if completeness not in COMPLETENESS_STATES:
        raise ValueError("invalid cache completeness")
    return {"available": True, "freshness": freshness, "age_seconds": age,
            "source_revision": cache.get("source_revision"), "completeness": completeness}


def derive_connectivity(observation: dict[str, Any]) -> str:
    local = observation.get("local_network", "unknown")
    provider = observation.get("provider_api", "unknown")
    auth = observation.get("authentication", "unknown")
    if local not in {"online", "offline", "unknown"}:
        raise ValueError("invalid local_network state")
    if provider not in {"online", "offline", "unknown"}:
        raise ValueError("invalid provider_api state")
    if auth not in {"valid", "expired", "unknown"}:
        raise ValueError("invalid authentication state")
    if type(observation.get("rate_limited", False)) is not bool:
        raise ValueError("rate_limited must be boolean")
    if type(observation.get("service_degraded", False)) is not bool:
        raise ValueError("service_degraded must be boolean")
    if local == "offline":
        return "offline"
    if local == "unknown" or provider == "unknown" or auth == "unknown":
        return "unknown"
    if provider == "offline":
        return "provider_unavailable"
    if auth == "expired":
        return "auth_required"
    if observation.get("rate_limited") or observation.get("service_degraded"):
        return "degraded"
    return "online"


def build_snapshot(observation: dict[str, Any], now: datetime | None = None) -> dict[str, Any]:
    if not isinstance(observation, dict) or observation.get("schema_version") != 1:
        raise ValueError("unsupported or missing observation schema_version")
    observed_at = parse_time(observation["observed_at"])
    current = now or datetime.now(timezone.utc)
    if current.tzinfo is None:
        raise ValueError("current time must include a timezone")
    state = derive_connectivity(observation)
    cached = cache_state(observation.get("cache"), current.astimezone(timezone.utc))
    live = state == "online"
    return {
        "schema_version": 1,
        "observed_at": observed_at.isoformat().replace("+00:00", "Z"),
        "state": state,
        "capabilities": {
            "read_live": live, "read_cached": cached["available"],
            "plan_locally": True, "validate_locally": True,
            "request_authorization": live, "execute_mutation": False,
        },
        "cache": cached,
        "provenance": {
            "observation_source": observation.get("source", "unspecified"),
            "provider": observation.get("provider", "unspecified"),
        },
        "read_only": True,
    }


def create_proposal(request: dict[str, Any]) -> dict[str, Any]:
    required = ("operation_id", "idempotency_key", "target", "inputs",
                "action_class", "created_at", "expires_at")
    if not isinstance(request, dict):
        raise ValueError("proposal must be an object")
    missing = [key for key in required if key not in request]
    if missing:
        raise ValueError("missing proposal fields: " + ", ".join(missing))
    if not isinstance(request["target"], dict) or not request["target"]:
        raise ValueError("proposal target must be a non-empty exact-target object")
    if not isinstance(request["inputs"], dict):
        raise ValueError("proposal inputs must be an object")
    if request["action_class"] not in {"read_only", "mutation"}:
        raise ValueError("unsupported action_class")
    created, expires = parse_time(request["created_at"]), parse_time(request["expires_at"])
    if expires <= created:
        raise ValueError("proposal expiry must be later than creation")
    forbidden = {"token", "password", "secret", "private_key", "authorization"}
    def inspect(value: Any) -> None:
        if isinstance(value, dict):
            for key, child in value.items():
                if any(part in key.casefold() for part in forbidden):
                    raise ValueError("secret-like proposal fields are forbidden")
                inspect(child)
        elif isinstance(value, list):
            for child in value:
                inspect(child)
    inspect(request["target"])
    inspect(request["inputs"])
    proposal = {key: request[key] for key in required}
    proposal["target_fingerprint"] = canonical_digest(request["target"])
    proposal["inputs_fingerprint"] = canonical_digest(request["inputs"])
    proposal["status"] = "proposed"
    proposal["auto_execute"] = False
    return proposal


def reconcile_proposal(proposal: dict[str, Any], connectivity: dict[str, Any],
                       current_target: dict[str, Any], now: datetime | None = None) -> dict[str, Any]:
    current = now or datetime.now(timezone.utc)
    if parse_time(proposal["expires_at"]) <= current:
        decision = "expired"
    elif connectivity.get("state") != "online":
        decision = "deferred_offline_or_degraded"
    elif canonical_digest(current_target) != proposal.get("target_fingerprint"):
        decision = "replan_required"
    else:
        decision = "ready_for_fresh_authorization"
    return {
        "operation_id": proposal["operation_id"], "decision": decision,
        "auto_execute": False, "replay": False,
        "requires_fresh_authorization": proposal["action_class"] == "mutation",
        "requires_precondition_recheck": True, "requires_new_plan_if_drifted": True,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", required=True, help="JSON envelope for selected mode")
    parser.add_argument("--output", help="write JSON result to this path")
    parser.add_argument("--mode", choices=("snapshot", "proposal", "reconcile"), default="snapshot")
    args = parser.parse_args()
    payload = json.loads(Path(args.input).read_text(encoding="utf-8"))
    if args.mode == "snapshot":
        result = build_snapshot(payload)
    elif args.mode == "proposal":
        result = create_proposal(payload)
    else:
        result = reconcile_proposal(
            payload["proposal"], payload["connectivity"], payload["current_target"],
            parse_time(payload["now"]) if payload.get("now") else None,
        )
    rendered = json.dumps(result, indent=2, sort_keys=True) + "\n"
    if args.output:
        Path(args.output).write_text(rendered, encoding="utf-8")
    else:
        print(rendered, end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
