#!/usr/bin/env python3
"""Offline, read-only infrastructure blocker classifier for FSA.

Consumes captured observations only. It does not probe hosts, call providers,
load credentials, change infrastructure, dispatch workflows, or remediate.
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

VERSION = "1.0"
CATEGORIES = {
    "runner_availability", "runner_capacity", "runtime_availability",
    "cpu_pressure", "memory_pressure", "disk_pressure", "storage",
    "network", "dns", "tls", "service_availability", "provider_quota",
    "provider_rate_limit", "artifact_registry", "clock_sync",
    "configuration_drift", "compatibility", "unknown",
}
STATUSES = {"blocked", "degraded", "clear", "unknown"}
COMPLETENESS = {"complete", "partial", "unknown"}
TOP_LEVEL_FIELDS = {
    "schema_version", "inventory_completeness", "sources_scanned", "observations",
}
OBSERVATION_FIELDS = {
    "operation_id", "source", "category", "status", "scope", "observed_at",
    "completeness", "evidence_refs", "reason", "severity",
}
SEVERITIES = {"critical", "high", "medium", "low", "unknown"}
SECRET_KEY = re.compile(r"(token|secret|password|authorization|private[_-]?key|cookie|credential)", re.I)


def canonical(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def parse_timestamp(value: Any) -> datetime | None:
    if not isinstance(value, str) or not value.strip():
        return None
    try:
        stamp = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if stamp.tzinfo is None:
            return None
        return stamp.astimezone(timezone.utc)
    except ValueError:
        return None


def reject_secrets(value: Any, path: str = "$") -> None:
    if isinstance(value, Mapping):
        for key, child in value.items():
            if SECRET_KEY.search(str(key)):
                raise ValueError(f"secret-like field is forbidden at {path}.{key}")
            reject_secrets(child, f"{path}.{key}")
    elif isinstance(value, list):
        for index, child in enumerate(value):
            reject_secrets(child, f"{path}[{index}]")


def stable_id(prefix: str, payload: Mapping[str, Any]) -> str:
    digest = hashlib.sha256(canonical(payload).encode("utf-8")).hexdigest()
    return f"{prefix}:{digest[:24]}"


def validate_snapshot(snapshot: Mapping[str, Any]) -> list[str]:
    errors: list[str] = []
    if not isinstance(snapshot, Mapping):
        return ["snapshot must be an object"]
    extra = set(snapshot) - TOP_LEVEL_FIELDS
    if extra:
        errors.append(f"unsupported top-level field(s): {', '.join(sorted(map(str, extra)))}")
    if snapshot.get("schema_version") != VERSION:
        errors.append("schema_version must be '1.0'")
    inventory_state = snapshot.get("inventory_completeness")
    if not isinstance(inventory_state, str) or inventory_state not in COMPLETENESS:
        errors.append("inventory_completeness must be complete, partial, or unknown")
    sources = snapshot.get("sources_scanned")
    if not isinstance(sources, list) or any(
        not isinstance(source, str) or not source.strip() for source in sources
    ):
        errors.append("sources_scanned must be an array of non-empty source identifiers")
    elif len(sources) != len(set(sources)):
        errors.append("sources_scanned entries must be unique")
    observations = snapshot.get("observations")
    if not isinstance(observations, list):
        errors.append("observations must be an array")
        return errors
    for index, item in enumerate(observations):
        prefix = f"observations[{index}]"
        if not isinstance(item, Mapping):
            errors.append(f"{prefix} must be an object")
            continue
        extra = set(item) - OBSERVATION_FIELDS
        if extra:
            errors.append(f"{prefix} has unsupported field(s): {', '.join(sorted(map(str, extra)))}")
        operation_id = item.get("operation_id")
        if "operation_id" in item and (
            not isinstance(operation_id, str) or not operation_id.strip()
        ):
            errors.append(f"{prefix}.operation_id must be a non-empty string when supplied")
        for field in ("source", "category", "status", "scope", "observed_at", "completeness"):
            if not isinstance(item.get(field), str) or not item[field].strip():
                errors.append(f"{prefix}.{field} must be a non-empty string")
        category = item.get("category")
        if not isinstance(category, str) or category not in CATEGORIES:
            errors.append(f"{prefix}.category is unsupported")
        status = item.get("status")
        if not isinstance(status, str) or status not in STATUSES:
            errors.append(f"{prefix}.status is unsupported")
        completeness = item.get("completeness")
        if not isinstance(completeness, str) or completeness not in COMPLETENESS:
            errors.append(f"{prefix}.completeness is unsupported")
        severity = item.get("severity")
        if severity is not None and (not isinstance(severity, str) or severity not in SEVERITIES):
            errors.append(f"{prefix}.severity is unsupported")
        if item.get("reason") is not None and not isinstance(item.get("reason"), str):
            errors.append(f"{prefix}.reason must be a string")
        refs = item.get("evidence_refs", [])
        if not isinstance(refs, list):
            errors.append(f"{prefix}.evidence_refs must be an array")
        elif any(not isinstance(ref, str) or not ref.strip() for ref in refs):
            errors.append(f"{prefix}.evidence_refs entries must be non-empty strings")
        elif len(refs) != len(set(refs)):
            errors.append(f"{prefix}.evidence_refs entries must be unique")
    return errors


def evaluate(snapshot: Mapping[str, Any], as_of: datetime | None = None,
             max_age_seconds: int = 3600) -> dict[str, Any]:
    reject_secrets(snapshot)
    errors = validate_snapshot(snapshot)
    if errors:
        raise ValueError("; ".join(errors))
    if isinstance(max_age_seconds, bool) or not isinstance(max_age_seconds, int) or max_age_seconds < 0:
        raise ValueError("max_age_seconds must be a non-negative integer")
    as_of = as_of or datetime.now(timezone.utc)
    if not isinstance(as_of, datetime) or as_of.tzinfo is None:
        raise ValueError("as_of must be a timezone-aware datetime")

    # Conflicting fresh claims for the same operation/source/category/scope
    # must not be interpreted independently as a healthy or blocked result.
    claims: dict[tuple[Any, Any, Any, Any], set[str]] = {}
    for item in snapshot["observations"]:
        key = (item.get("operation_id"), item["source"], item["category"], item["scope"])
        claims.setdefault(key, set()).add(item["status"])
    conflicting = {key for key, statuses in claims.items() if len(statuses) > 1}

    findings: list[dict[str, Any]] = []
    for item in snapshot["observations"]:
        identity_key = (item.get("operation_id"), item["source"], item["category"], item["scope"])
        observed = parse_timestamp(item["observed_at"])
        age = None if observed is None else int((as_of - observed).total_seconds())
        fresh = age is not None and 0 <= age <= max_age_seconds
        complete = item["completeness"] == "complete" and fresh
        raw_status = item["status"]

        if identity_key in conflicting:
            disposition, severity = "inconclusive", "unknown"
            reason = "Conflicting status claims exist for the same operation, source, category, and scope."
        elif not complete or raw_status == "unknown":
            disposition, severity = "inconclusive", "unknown"
            reason = "Evidence is incomplete, stale, has an invalid timestamp, or reports unknown state."
        elif raw_status == "blocked":
            disposition, severity = "blocked", item.get("severity", "high")
            reason = item.get("reason") or "Source explicitly reports a blocking infrastructure condition."
        elif raw_status == "degraded":
            disposition, severity = "degraded", item.get("severity", "medium")
            reason = item.get("reason") or "Source explicitly reports degraded infrastructure."
        else:
            disposition, severity = "clear", "none"
            reason = "Fresh, complete source evidence explicitly reports the condition clear."

        identity = {
            "operation_id": item.get("operation_id"),
            "source": item["source"],
            "category": item["category"],
            "scope": item["scope"],
        }
        findings.append({
            "blocker_id": stable_id("fsa-blocker", identity),
            **identity,
            "disposition": disposition,
            "severity": severity,
            "reason": reason,
            "observed_at": item["observed_at"],
            "age_seconds": age,
            "fresh": fresh,
            "completeness": item["completeness"],
            "evidence_refs": sorted(set(item.get("evidence_refs", []))),
            "resume_condition": (
                "Obtain fresh, complete evidence that the condition is clear."
                if disposition in {"blocked", "degraded", "inconclusive"} else
                "No blocker remains in this observation; operation authorization and other gates still apply."
            ),
        })

    findings.sort(key=lambda row: (row["blocker_id"], row["disposition"]))
    counts = {state: sum(1 for row in findings if row["disposition"] == state)
              for state in ("blocked", "degraded", "clear", "inconclusive")}
    return {
        "schema_version": VERSION,
        "engine": "fsa-infrastructure-blocker",
        "mode": "offline-read-only",
        "as_of": as_of.astimezone(timezone.utc).isoformat().replace("+00:00", "Z"),
        "max_age_seconds": max_age_seconds,
        "inventory_completeness": snapshot["inventory_completeness"],
        "sources_scanned": sorted(set(snapshot["sources_scanned"])),
        "findings": findings,
        "summary": counts,
        "safe_to_resume": (
            bool(findings)
            and snapshot["inventory_completeness"] == "complete"
            and bool(snapshot["sources_scanned"])
            and counts["blocked"] == 0
            and counts["degraded"] == 0
            and counts["inconclusive"] == 0
        ),
        "limitations": [
            "Only captured observations are evaluated; no live infrastructure probe is performed.",
            "A clear finding is not authorization and does not prove application-level success.",
            "No remediation, provisioning, restart, quota change, dispatch, or provider mutation is performed.",
            "An empty or partial inventory cannot establish fleet health.",
        ],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", help="Captured infrastructure observations JSON")
    parser.add_argument("--output", help="Write report JSON to this path")
    parser.add_argument("--as-of", help="Pinned timezone-aware ISO-8601 evaluation time")
    parser.add_argument("--max-age-seconds", type=int, default=3600)
    args = parser.parse_args()
    try:
        snapshot = json.loads(Path(args.input).read_text(encoding="utf-8"))
        as_of = parse_timestamp(args.as_of) if args.as_of else None
        if args.as_of and as_of is None:
            raise ValueError("--as-of must be a timezone-aware ISO-8601 timestamp")
        report = evaluate(snapshot, as_of=as_of, max_age_seconds=args.max_age_seconds)
        rendered = json.dumps(report, indent=2, sort_keys=True) + "\n"
    except (OSError, json.JSONDecodeError, ValueError) as exc:
        print(f"infrastructure-blocker: rejected: {exc}", file=sys.stderr)
        return 1
    if args.output:
        Path(args.output).write_text(rendered, encoding="utf-8")
    else:
        sys.stdout.write(rendered)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
