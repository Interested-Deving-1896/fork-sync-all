#!/usr/bin/env python3
"""Assess a revision-pinned provider-neutral fleet inventory snapshot offline.

The evaluator consumes supplied observations only. It does not enumerate
providers, read credentials, dispatch workflows, or mutate repositories.
A migration is ready only when every required capability has fresh verified
evidence and the relevant inventory sources declare complete coverage.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

SOURCE_STATES = {"complete", "partial", "inaccessible", "stale"}
CAPABILITY_STATES = {"declared", "observed", "probed", "verified", "unsupported", "unknown"}


class AssessmentError(ValueError):
    """Input evidence cannot be assessed safely."""


def _text(value: Any, field: str) -> str:
    if not isinstance(value, str) or not value.strip() or len(value) > 256:
        raise AssessmentError(f"{field} must be a non-empty string of at most 256 characters")
    return value.strip()


def _timestamp(value: Any, field: str) -> datetime:
    if not isinstance(value, str) or not value.strip():
        raise AssessmentError(f"{field} must be an RFC 3339 timestamp")
    text = value.strip()
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError as exc:
        raise AssessmentError(f"{field} is not a valid RFC 3339 timestamp") from exc
    if parsed.tzinfo is None:
        raise AssessmentError(f"{field} must include a timezone")
    return parsed.astimezone(timezone.utc)


def _unique(items: Any, field: str, identity: str) -> dict[str, dict[str, Any]]:
    if not isinstance(items, list):
        raise AssessmentError(f"{field} must be an array")
    result: dict[str, dict[str, Any]] = {}
    for item in items:
        if not isinstance(item, dict):
            raise AssessmentError(f"{field} entries must be objects")
        key = _text(item.get(identity), f"{field}.{identity}")
        if key in result:
            raise AssessmentError(f"duplicate {field} identity: {key}")
        result[key] = item
    return result


def assess(document: dict[str, Any], now: datetime | None = None) -> dict[str, Any]:
    if not isinstance(document, dict) or document.get("schema_version") != "1.0":
        raise AssessmentError("schema_version must be '1.0'")
    operation_id = _text(document.get("operation_id"), "operation_id")
    max_age = document.get("max_age_seconds", 86400)
    if isinstance(max_age, bool) or not isinstance(max_age, int) or not 1 <= max_age <= 31536000:
        raise AssessmentError("max_age_seconds must be an integer from 1 to 31536000")
    now = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
    requirements = document.get("requirements")
    if not isinstance(requirements, list) or not requirements:
        raise AssessmentError("requirements must be a non-empty array")
    required_names = []
    for requirement in requirements:
        if not isinstance(requirement, dict):
            raise AssessmentError("requirement entries must be objects")
        name = _text(requirement.get("capability"), "requirements.capability")
        if requirement.get("required_state", "verified") != "verified":
            raise AssessmentError("required_state must be 'verified'; weaker states cannot qualify migration")
        required_names.append(name)
    if len(required_names) != len(set(required_names)):
        raise AssessmentError("requirements contain duplicate capability names")

    sources = _unique(document.get("sources"), "sources", "source_id")
    if not sources:
        raise AssessmentError("sources must contain at least one observation source")
    normalized_sources: dict[str, dict[str, Any]] = {}
    source_counts = {state: 0 for state in SOURCE_STATES}
    for source_id, source in sources.items():
        completeness = source.get("completeness")
        if completeness not in SOURCE_STATES:
            raise AssessmentError(f"source {source_id}: invalid completeness state")
        source_counts[completeness] += 1
        normalized_sources[source_id] = {
            "source_id": source_id,
            "source_kind": _text(source.get("source_kind"), f"source {source_id}.source_kind"),
            "source_revision": _text(source.get("source_revision"), f"source {source_id}.source_revision"),
            "observed_at": _timestamp(source.get("observed_at"), f"source {source_id}.observed_at"),
            "completeness": completeness,
        }

    observations = document.get("observations")
    if not isinstance(observations, list) or not observations:
        raise AssessmentError("observations must be a non-empty array")
    by_resource: dict[str, list[dict[str, Any]]] = {}
    for index, observation in enumerate(observations):
        if not isinstance(observation, dict):
            raise AssessmentError("observation entries must be objects")
        source_id = _text(observation.get("source_id"), f"observations[{index}].source_id")
        if source_id not in normalized_sources:
            raise AssessmentError(f"observation {index} references unknown source {source_id}")
        resources = observation.get("resources")
        if not isinstance(resources, list):
            raise AssessmentError(f"observation {index} resources must be an array")
        source = normalized_sources[source_id]
        for resource in resources:
            if not isinstance(resource, dict):
                raise AssessmentError(f"observation {index} resource entries must be objects")
            resource_id = _text(resource.get("resource_id"), "resource_id")
            resource_kind = _text(resource.get("resource_kind"), f"{resource_id}.resource_kind")
            capabilities = resource.get("capabilities")
            if not isinstance(capabilities, list):
                raise AssessmentError(f"resource {resource_id} capabilities must be an array")
            seen = set()
            normalized_capabilities = []
            for capability in capabilities:
                if not isinstance(capability, dict):
                    raise AssessmentError(f"resource {resource_id} capability entries must be objects")
                name = _text(capability.get("name"), f"{resource_id}.capability.name")
                state = capability.get("state")
                if state not in CAPABILITY_STATES:
                    raise AssessmentError(f"resource {resource_id}: invalid state for capability {name}")
                if name in seen:
                    raise AssessmentError(f"resource {resource_id}: duplicate capability {name}")
                seen.add(name)
                evidence_ref = capability.get("evidence_ref")
                if evidence_ref is not None:
                    evidence_ref = _text(evidence_ref, f"{resource_id}.{name}.evidence_ref")
                normalized_capabilities.append({
                    "name": name, "state": state, "evidence_ref": evidence_ref,
                })
            by_resource.setdefault(resource_id, []).append({
                "resource_kind": resource_kind,
                "source_id": source_id,
                "source": source,
                "capabilities": normalized_capabilities,
            })

    resources_out = []
    global_incomplete = any(state != "complete" for state in source_counts if False)
    global_incomplete = any(source["completeness"] != "complete" for source in normalized_sources.values())
    for resource_id in sorted(by_resource):
        entries = by_resource[resource_id]
        kinds = {entry["resource_kind"] for entry in entries}
        source_ids = sorted({entry["source_id"] for entry in entries})
        if len(kinds) != 1:
            kind = "conflict"
            readiness = "inconclusive"
        else:
            kind = next(iter(kinds))
            readiness = "ready"
        capability_results = []
        for required in sorted(required_names):
            evidence = []
            for entry in entries:
                for capability in entry["capabilities"]:
                    if capability["name"] == required:
                        source = entry["source"]
                        age = (now - source["observed_at"]).total_seconds()
                        stale = age < 0 or age > max_age or source["completeness"] == "stale"
                        evidence.append({
                            "state": capability["state"],
                            "source_id": entry["source_id"],
                            "evidence_ref": capability["evidence_ref"],
                            "fresh": not stale,
                        })
            fresh = [item for item in evidence if item["fresh"]]
            states = {item["state"] for item in fresh}
            refs = sorted({item["evidence_ref"] for item in fresh if item["evidence_ref"]})
            evidence_sources = sorted({item["source_id"] for item in fresh})
            if "unsupported" in states and "verified" in states:
                state = "conflict"
            elif "unsupported" in states:
                state = "unsupported"
            elif "verified" in states:
                state = "verified"
            elif evidence and not fresh:
                state = "stale"
            elif states:
                state = "unverified"
            else:
                state = "unknown"
            capability_results.append({
                "capability": required,
                "state": state,
                "evidence_refs": refs,
                "source_ids": evidence_sources,
            })
        states = {item["state"] for item in capability_results}
        if "unsupported" in states:
            readiness = "blocked"
        elif "conflict" in states:
            readiness = "inconclusive"
        elif states != {"verified"}:
            readiness = "inconclusive"
        if readiness == "ready":
            relevant_sources = [normalized_sources[source_id] for source_id in source_ids]
            if any(source["completeness"] != "complete" for source in relevant_sources):
                readiness = "inconclusive"
        resources_out.append({
            "resource_id": resource_id,
            "resource_kind": kind,
            "source_ids": source_ids,
            "migration_readiness": readiness,
            "capabilities": capability_results,
        })

    canonical = json.dumps({
        "operation_id": operation_id,
        "requirements": sorted(required_names),
        "resources": resources_out,
    }, sort_keys=True, separators=(",", ":"))
    overall = "partial" if global_incomplete or any(
        item["migration_readiness"] == "inconclusive" for item in resources_out
    ) else "assessed"
    return {
        "schema_version": "1.0",
        "capability": "fsa.fleet-inventory-migration-assessment",
        "operation_id": operation_id,
        "assessment_id": "fsa-fleet-" + hashlib.sha256(canonical.encode()).hexdigest()[:20],
        "generated_at": now.isoformat(timespec="seconds").replace("+00:00", "Z"),
        "inventory_scope": "supplied_provider_neutral_observations",
        "assessment_state": overall,
        "policy": {
            "max_age_seconds": max_age,
            "required_capability_state": "verified",
            "weaker_states_qualify": False,
        },
        "coverage": {
            "sources": len(normalized_sources),
            "observations": len(observations),
            "resources": len(resources_out),
            "source_completeness_counts": source_counts,
            "external_provider_calls": 0,
            "credential_values_read": 0,
            "workflow_dispatches": 0,
            "runner_allocations": 0,
            "repository_mutations": 0,
        },
        "resources": resources_out,
        "limitations": [
            "Only supplied revision-pinned observations were assessed; no provider enumeration was performed.",
            "Declared, observed and probed capability states do not satisfy a verified requirement.",
            "Partial, inaccessible, stale, conflicting or missing evidence remains inconclusive.",
            "This report is not authorization to migrate, dispatch, allocate runners or mutate a target.",
        ],
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", required=True, type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args(argv)
    try:
        document = json.loads(args.input.read_text(encoding="utf-8"))
        report = assess(document)
    except (OSError, json.JSONDecodeError, AssessmentError) as exc:
        print(f"fleet-inventory-assessment: error: {exc}", file=sys.stderr)
        return 1
    rendered = json.dumps(report, indent=2, sort_keys=True) + "\n"
    if args.output:
        args.output.write_text(rendered, encoding="utf-8")
    else:
        sys.stdout.write(rendered)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
