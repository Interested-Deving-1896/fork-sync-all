#!/usr/bin/env python3
"""Offline normalizer and reconciler for captured Git-platform state.

This module deliberately has no provider clients, network access, credential
loading, dispatch, or mutation capability. Inputs are captured JSON fixtures.
A normalized observation is evidence about its capture, not proof of complete
live platform state unless its coverage metadata says so.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping

SCHEMA_VERSION = "1.0"
OUTCOMES = {"verified", "divergent", "stale", "incomplete",
            "unsupported", "inaccessible", "unknown"}
_SECRET_KEY = re.compile(
    r"(token|secret|password|authorization|private[_-]?key|cookie|credential)",
    re.IGNORECASE,
)
_ALLOWED_ACCESS = {"accessible", "inaccessible", "unknown"}


def canonical_json(value: Any) -> str:
    """Serialize deterministically for stable digests and fixture comparisons."""
    return json.dumps(value, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=False, allow_nan=False)


def _safe_value(value: Any) -> Any:
    """Drop secret-like fields recursively; never retain their values."""
    if isinstance(value, Mapping):
        return {str(key): _safe_value(item) for key, item in value.items()
                if not _SECRET_KEY.search(str(key))}
    if isinstance(value, list):
        return [_safe_value(item) for item in value]
    if isinstance(value, float) and (value != value or abs(value) == float("inf")):
        raise ValueError("non-finite numeric values are not valid evidence")
    if isinstance(value, (str, int, float, bool)) or value is None:
        return value
    raise ValueError(f"unsupported JSON value type: {type(value).__name__}")


def _timestamp(value: Any) -> datetime:
    if not isinstance(value, str) or not value.strip():
        raise ValueError("observed_at must be a non-empty ISO-8601 timestamp")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValueError("observed_at must be a valid ISO-8601 timestamp") from exc
    if parsed.tzinfo is None:
        raise ValueError("observed_at must include a timezone")
    return parsed.astimezone(timezone.utc)


def validate_snapshot(snapshot: Mapping[str, Any]) -> list[str]:
    errors: list[str] = []
    if snapshot.get("schema_version") != SCHEMA_VERSION:
        errors.append("schema_version must be 1.0")
    for key in ("provider", "instance", "observed_at"):
        if not isinstance(snapshot.get(key), str) or not snapshot[key].strip():
            errors.append(f"{key} must be a non-empty string")
    try:
        if isinstance(snapshot.get("observed_at"), str):
            _timestamp(snapshot["observed_at"])
    except ValueError as exc:
        errors.append(str(exc))
    if snapshot.get("access_state", "accessible") not in _ALLOWED_ACCESS:
        errors.append("access_state must be accessible, inaccessible, or unknown")
    coverage = snapshot.get("coverage")
    if not isinstance(coverage, Mapping):
        errors.append("coverage must be an object")
    else:
        if not isinstance(coverage.get("complete"), bool):
            errors.append("coverage.complete must be boolean")
        if not isinstance(coverage.get("pagination_complete"), bool):
            errors.append("coverage.pagination_complete must be boolean")
        if not isinstance(coverage.get("resource_types"), list):
            errors.append("coverage.resource_types must be an array")
    resources = snapshot.get("resources")
    if not isinstance(resources, list):
        errors.append("resources must be an array")
    else:
        seen: set[tuple[str, str]] = set()
        for index, resource in enumerate(resources):
            if not isinstance(resource, Mapping):
                errors.append(f"resources[{index}] must be an object")
                continue
            for key in ("resource_type", "native_id"):
                if not isinstance(resource.get(key), str) or not resource[key].strip():
                    errors.append(f"resources[{index}].{key} must be a non-empty string")
            if isinstance(resource.get("resource_type"), str) and isinstance(resource.get("native_id"), str):
                identity = (resource["resource_type"], resource["native_id"])
                if identity in seen:
                    errors.append(f"duplicate native resource identity: {identity[0]}/{identity[1]}")
                seen.add(identity)
            if not isinstance(resource.get("attributes", {}), Mapping):
                errors.append(f"resources[{index}].attributes must be an object")
    return errors


def normalize_snapshot(snapshot: Mapping[str, Any]) -> dict[str, Any]:
    """Normalize a captured snapshot without erasing provider-native identity."""
    errors = validate_snapshot(snapshot)
    if errors:
        raise ValueError("; ".join(errors))
    safe_resources = []
    for resource in snapshot["resources"]:
        safe_resources.append({
            "resource_type": resource["resource_type"],
            "native_id": resource["native_id"],
            "attributes": _safe_value(resource.get("attributes", {})),
        })
    safe_resources.sort(key=lambda item: (item["resource_type"], item["native_id"]))
    normalized = {
        "schema_version": SCHEMA_VERSION,
        "provider": snapshot["provider"],
        "instance": snapshot["instance"],
        "observed_at": _timestamp(snapshot["observed_at"]).isoformat().replace("+00:00", "Z"),
        "access_state": snapshot.get("access_state", "accessible"),
        "coverage": {
            "complete": snapshot["coverage"]["complete"],
            "pagination_complete": snapshot["coverage"]["pagination_complete"],
            "resource_types": sorted(set(snapshot["coverage"]["resource_types"])),
        },
        "resources": safe_resources,
        "provenance": _safe_value(snapshot.get("provenance", {})),
    }
    normalized["snapshot_digest"] = hashlib.sha256(
        canonical_json(normalized).encode("utf-8")
    ).hexdigest()
    return normalized


def _freshness(snapshot: Mapping[str, Any], now: datetime, max_age_seconds: int) -> str:
    observed = _timestamp(snapshot["observed_at"])
    age = (now.astimezone(timezone.utc) - observed).total_seconds()
    if age < 0:
        return "unknown"
    return "stale" if age > max_age_seconds else "fresh"


def reconcile(observed: Mapping[str, Any], desired: Mapping[str, Any],
              now: datetime | None = None, max_age_seconds: int = 86400) -> dict[str, Any]:
    """Compare desired resources with a normalized captured observation.

    This function reports evidence status only. It never plans or performs a
    provider mutation and does not infer unsupported provider equivalence.
    """
    if max_age_seconds < 0:
        raise ValueError("max_age_seconds must be non-negative")
    current = now or datetime.now(timezone.utc)
    if current.tzinfo is None:
        raise ValueError("now must include a timezone")
    if observed.get("schema_version") != SCHEMA_VERSION:
        raise ValueError("observed snapshot must be normalized schema version 1.0")
    if desired.get("schema_version") != SCHEMA_VERSION:
        raise ValueError("desired state must use schema version 1.0")
    provider = observed.get("provider")
    instance = observed.get("instance")
    if not isinstance(provider, str) or not isinstance(instance, str):
        raise ValueError("observed provider and instance identity are required")
    access = observed.get("access_state", "unknown")
    coverage = observed.get("coverage", {})
    resources = observed.get("resources", [])
    if not isinstance(coverage, Mapping) or not isinstance(resources, list):
        raise ValueError("observed coverage/resources are malformed")
    observed_by_key = {
        (item.get("resource_type"), item.get("native_id")): item
        for item in resources if isinstance(item, Mapping)
    }
    freshness = _freshness(observed, current, max_age_seconds)
    results = []
    for target in desired.get("resources", []):
        if not isinstance(target, Mapping):
            results.append({"outcome": "unknown", "reason": "malformed desired resource"})
            continue
        resource_type = target.get("resource_type")
        native_id = target.get("native_id")
        if target.get("supported") is False:
            outcome, reason = "unsupported", "resource type is explicitly unsupported"
        elif access == "inaccessible":
            outcome, reason = "inaccessible", "provider observation is inaccessible"
        elif access != "accessible":
            outcome, reason = "unknown", "provider access state is not verified"
        elif freshness == "unknown":
            outcome, reason = "unknown", "observation timestamp is in the future"
        elif freshness == "stale":
            outcome, reason = "stale", "observation exceeds the configured freshness window"
        elif coverage.get("complete") is not True or coverage.get("pagination_complete") is not True:
            outcome, reason = "incomplete", "observation or pagination coverage is incomplete"
        elif resource_type not in coverage.get("resource_types", []):
            outcome, reason = "incomplete", "requested resource type is outside observed coverage"
        elif not isinstance(resource_type, str) or not isinstance(native_id, str):
            outcome, reason = "unknown", "desired resource identity is incomplete"
        else:
            found = observed_by_key.get((resource_type, native_id))
            if found is None:
                outcome, reason = "divergent", "resource is absent from a complete observation"
            elif _safe_value(found.get("attributes", {})) == _safe_value(target.get("attributes", {})):
                outcome, reason = "verified", "observed attributes match desired attributes"
            else:
                outcome, reason = "divergent", "observed attributes differ from desired attributes"
        results.append({
            "resource_type": resource_type,
            "native_id": native_id,
            "outcome": outcome,
            "reason": reason,
        })
    return {
        "schema_version": SCHEMA_VERSION,
        "provider": provider,
        "instance": instance,
        "observed_at": observed.get("observed_at"),
        "freshness": freshness,
        "execution_enabled": False,
        "mutation_enabled": False,
        "results": results,
        "summary": {name: sum(1 for item in results if item["outcome"] == name)
                    for name in sorted(OUTCOMES)},
    }


def _load(path: str) -> Any:
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"cannot read JSON input {path}: {exc}") from exc


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("snapshot", help="captured provider snapshot JSON")
    parser.add_argument("--normalize", action="store_true", help="normalize snapshot only")
    parser.add_argument("--desired", help="desired-state JSON for reconciliation")
    parser.add_argument("--max-age-seconds", type=int, default=86400)
    args = parser.parse_args(argv)
    try:
        normalized = normalize_snapshot(_load(args.snapshot))
        result = normalized if args.normalize else reconcile(
            normalized, _load(args.desired) if args.desired else {},
            max_age_seconds=args.max_age_seconds,
        )
        print(json.dumps(result, indent=2, sort_keys=True))
        return 0
    except (ValueError, TypeError) as exc:
        print(json.dumps({"status": "rejected", "error": str(exc)}))
        return 1


if __name__ == "__main__":
    sys.exit(main())
