#!/usr/bin/env python3
"""Shared, read-only FSA failure lifecycle contract and analysis primitives."""
from __future__ import annotations
import argparse
import json
import sys
from datetime import datetime
from pathlib import Path
from typing import Any

CONTRACT_VERSION = "1.0.0"
BOUNDARIES = {"startup", "shutdown"}
FRESHNESS = {"fresh", "stale", "unknown"}
COMPLETENESS = {"complete", "partial", "unknown"}
SIGNALS = {
    "initialization_failed", "dependency_unavailable", "configuration_invalid",
    "dispatch_rejected", "runner_unavailable", "execution_started",
    "stop_timeout", "cancel_failed", "cleanup_failed", "resource_drain_failed",
    "termination_unconfirmed", "termination_confirmed", "cleanup_verified",
}
SUBJECT_KINDS = {
    "repository", "project", "workflow", "pipeline", "run", "job", "step",
    "service", "runner", "runtime", "environment", "other",
}
OBSERVATION_KEYS = {
    "contract_version", "failure_id", "operation_id", "boundary", "stage",
    "subject", "provider", "native_status", "native_code", "signal",
    "observed_at", "collected_at", "freshness", "completeness", "provenance",
    "evidence_refs", "related_failure_ids",
}

def _is_text(value: Any, limit: int = 500) -> bool:
    return isinstance(value, str) and bool(value.strip()) and len(value) <= limit

def _valid_timestamp(value: Any) -> bool:
    if not isinstance(value, str):
        return False
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return False
    return parsed.tzinfo is not None

def validate_observation(item: Any) -> list[str]:
    errors: list[str] = []
    if not isinstance(item, dict):
        return ["observation must be an object"]
    missing = sorted({"contract_version", "failure_id", "operation_id", "boundary", "stage",
        "subject", "provider", "native_status", "signal", "observed_at", "collected_at",
        "freshness", "completeness", "provenance", "evidence_refs"} - item.keys())
    if missing:
        errors.append("missing required fields: " + ", ".join(missing))
    unknown = sorted(item.keys() - OBSERVATION_KEYS)
    if unknown:
        errors.append("unknown fields: " + ", ".join(unknown))
    if item.get("contract_version") != CONTRACT_VERSION:
        errors.append("unsupported contract_version")
    for field, limit in (("failure_id", 200), ("operation_id", 200), ("stage", 100),
                         ("provider", 100), ("native_status", 200)):
        if field in item and not _is_text(item[field], limit):
            errors.append(f"{field} must be a non-empty bounded string")
    boundary = item.get("boundary")
    if not isinstance(boundary, str) or boundary not in BOUNDARIES:
        errors.append("boundary must be startup or shutdown")
    signal = item.get("signal")
    if not isinstance(signal, str) or signal not in SIGNALS:
        errors.append("signal is unsupported")
    freshness = item.get("freshness")
    if not isinstance(freshness, str) or freshness not in FRESHNESS:
        errors.append("freshness is invalid")
    completeness = item.get("completeness")
    if not isinstance(completeness, str) or completeness not in COMPLETENESS:
        errors.append("completeness is invalid")
    if "native_code" in item and item["native_code"] is not None and type(item["native_code"]) not in (str, int):
        errors.append("native_code must be a string, integer, or null")
    for field in ("observed_at", "collected_at"):
        if field in item and not _valid_timestamp(item[field]):
            errors.append(f"{field} must be an offset-aware ISO-8601 timestamp")
    subject = item.get("subject")
    if not isinstance(subject, dict):
        errors.append("subject must be an object")
    else:
        extra = sorted(subject.keys() - {"kind", "identity"})
        if extra:
            errors.append("subject has unknown fields: " + ", ".join(extra))
        kind = subject.get("kind")
        if not isinstance(kind, str) or kind not in SUBJECT_KINDS:
            errors.append("subject.kind is invalid")
        if not _is_text(subject.get("identity"), 500):
            errors.append("subject.identity must be a non-empty bounded string")
    provenance = item.get("provenance")
    if not isinstance(provenance, dict):
        errors.append("provenance must be an object")
    else:
        extra = sorted(provenance.keys() - {"source", "collector", "collector_version", "source_revision"})
        if extra:
            errors.append("provenance has unknown fields: " + ", ".join(extra))
        for field, limit in (("source", 500), ("collector", 200), ("collector_version", 100)):
            if not _is_text(provenance.get(field), limit):
                errors.append(f"provenance.{field} is required and bounded")
        revision = provenance.get("source_revision")
        if revision is not None and (not isinstance(revision, str) or len(revision) > 200):
            errors.append("provenance.source_revision must be a string or null (max 200)")
    refs = item.get("evidence_refs")
    if not isinstance(refs, list) or any(not _is_text(ref, 1000) for ref in refs):
        errors.append("evidence_refs must be an array of non-empty bounded references")
    elif len(refs) != len(set(refs)):
        errors.append("evidence_refs contains duplicates")
    related = item.get("related_failure_ids", [])
    if not isinstance(related, list) or any(not _is_text(ref, 200) for ref in related):
        errors.append("related_failure_ids must be an array of non-empty IDs")
    elif len(related) != len(set(related)):
        errors.append("related_failure_ids contains duplicates")
    return errors

def load_observations(path: Path) -> list[Any]:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"cannot read observations: {exc}") from exc
    if not isinstance(value, list):
        raise ValueError("input must be a JSON array of observations")
    return value

def analyze(observations: list[Any], boundary: str, signal_map: dict[str, str]) -> dict[str, Any]:
    if not isinstance(boundary, str) or boundary not in BOUNDARIES:
        raise ValueError("boundary must be startup or shutdown")
    errors: list[dict[str, Any]] = []
    candidates: list[dict[str, Any]] = []
    seen: dict[str, dict[str, Any]] = {}
    duplicates: list[str] = []
    for index, item in enumerate(observations):
        issues = validate_observation(item)
        if issues:
            errors.append({"index": index, "errors": issues})
            continue
        if item["boundary"] != boundary:
            continue
        failure_id = item["failure_id"]
        if failure_id in seen:
            if item != seen[failure_id]:
                errors.append({"index": index, "errors": [f"conflicting duplicate failure_id: {failure_id}"]})
            else:
                duplicates.append(failure_id)
            continue
        seen[failure_id] = item
        candidates.append(item)
    findings: list[dict[str, Any]] = []
    for item in candidates:
        state, reason, classification = "inconclusive", "evidence_incomplete_or_stale", "unknown"
        if item["freshness"] == "fresh" and item["completeness"] == "complete":
            mapped = signal_map.get(item["signal"])
            if mapped:
                state, reason, classification = "failure_observed", "deterministic_signal_match", mapped
            elif item["signal"] in {"execution_started", "termination_confirmed", "cleanup_verified"}:
                state, reason, classification = "lifecycle_progress_observed", "progress_signal_not_failure", "progress"
            else:
                state, reason, classification = "no_matching_failure_signal", "no_failure_signal_in_supplied_observation", "unclassified"
        findings.append({
            "failure_id": item["failure_id"], "operation_id": item["operation_id"],
            "subject": item["subject"], "provider": item["provider"],
            "native_status": item["native_status"], "native_code": item.get("native_code"),
            "signal": item["signal"], "classification": classification,
            "analysis_status": state, "reason": reason,
            "observed_at": item["observed_at"], "collected_at": item["collected_at"],
            "evidence_refs": item["evidence_refs"],
            "related_failure_ids": item.get("related_failure_ids", []),
            "causation_established": False, "remediation_status": "not_attempted",
        })
    return {
        "contract_version": CONTRACT_VERSION, "engine_boundary": boundary,
        "analysis_status": "inconclusive" if errors or any(x["analysis_status"] == "inconclusive" for x in findings) else "completed",
        "read_only": True, "remediation_performed": False,
        "observations_received": len(observations), "observations_valid": len(candidates),
        "invalid_observations": errors, "duplicate_failure_ids": sorted(set(duplicates)),
        "findings": findings,
        "limitations": [
            "Analysis is limited to supplied observations and their declared completeness.",
            "Temporal or shared-operation correlation is not proof of causation.",
            "No provider, runner, service, runtime, or host mutation is performed.",
            "No diagnostic payloads or credential values are copied into this report.",
            "No matching signal is not proof that the system is healthy or failure-free."
        ],
    }

def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path, help="JSON array of normalized observations")
    parser.add_argument("--boundary", choices=sorted(BOUNDARIES), required=True)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    try:
        observations = load_observations(args.input)
        from startup_failure_analysis import STARTUP_SIGNALS
        from shutdown_failure_analysis import SHUTDOWN_SIGNALS
        mapping = STARTUP_SIGNALS if args.boundary == "startup" else SHUTDOWN_SIGNALS
        report = analyze(observations, args.boundary, mapping)
    except (ValueError, OSError) as exc:
        print(f"failure-lifecycle: {exc}", file=sys.stderr)
        return 2
    rendered = json.dumps(report, indent=2, sort_keys=True) + "\n"
    if args.output:
        args.output.write_text(rendered, encoding="utf-8")
    else:
        sys.stdout.write(rendered)
    return 1 if report["analysis_status"] == "inconclusive" else 0

if __name__ == "__main__":
    raise SystemExit(main())
