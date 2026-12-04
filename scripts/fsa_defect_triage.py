#!/usr/bin/env python3
"""Normalize defect observations into deterministic, read-only triage records."""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from datetime import datetime
from pathlib import Path
from typing import Any

REVISION_RE = re.compile(r"^[0-9a-fA-F]{40,64}$")
REPOSITORY_RE = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")
SOURCES = {"ci", "test", "static_analysis", "runtime", "dependency", "user_report", "provider_event"}
SEVERITIES = {"low", "medium", "high", "critical"}
CLASSIFICATIONS = {
    "source", "workflow_config", "infrastructure_provider", "flaky",
    "security_sensitive", "destructive", "production", "privileged_host",
    "device_firmware", "btrfs_incus_kernel_boot", "fleet_wide", "unknown",
}
HUMAN_REVIEW_CLASSES = CLASSIFICATIONS - {"source", "workflow_config", "infrastructure_provider", "flaky"}


class DefectInputError(ValueError):
    """An observation lacks valid identity, provenance, or classification."""


def _digest(value: Any) -> str:
    encoded = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


def _timestamp(value: Any) -> str:
    if not isinstance(value, str):
        raise DefectInputError("observed_at must be an ISO-8601 timestamp with timezone")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise DefectInputError("observed_at must be a valid ISO-8601 timestamp") from exc
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise DefectInputError("observed_at must include a timezone")
    return parsed.isoformat()


def normalize_observation(item: Any) -> dict[str, Any]:
    if not isinstance(item, dict):
        raise DefectInputError("each observation must be an object")
    repository = item.get("repository")
    if not isinstance(repository, str) or not REPOSITORY_RE.fullmatch(repository):
        raise DefectInputError("repository must use owner/repository form")
    component = item.get("component")
    if not isinstance(component, str) or not component.strip():
        raise DefectInputError("component is required")
    fingerprint = item.get("fingerprint")
    if not isinstance(fingerprint, str) or not fingerprint.strip():
        raise DefectInputError("fingerprint is required")
    revision = item.get("revision")
    if not isinstance(revision, str) or not REVISION_RE.fullmatch(revision):
        raise DefectInputError("revision must be a full 40-64 character Git SHA")
    source = item.get("source")
    if not isinstance(source, str) or source not in SOURCES:
        raise DefectInputError(f"source must be one of: {', '.join(sorted(SOURCES))}")
    severity = item.get("severity")
    if not isinstance(severity, str) or severity not in SEVERITIES:
        raise DefectInputError(f"severity must be one of: {', '.join(sorted(SEVERITIES))}")
    classification = item.get("classification")
    if not isinstance(classification, str) or classification not in CLASSIFICATIONS:
        raise DefectInputError(
            f"classification must be one of: {', '.join(sorted(CLASSIFICATIONS))}"
        )
    summary = item.get("summary")
    if not isinstance(summary, str) or not summary.strip():
        raise DefectInputError("summary is required")
    evidence_uri = item.get("evidence_uri", "")
    if not isinstance(evidence_uri, str):
        raise DefectInputError("evidence_uri must be a string")

    occurrence = {
        "source": source,
        "revision": revision.lower(),
        "observed_at": _timestamp(item.get("observed_at")),
        "summary": summary.strip(),
        "evidence_uri": evidence_uri,
    }
    occurrence["occurrence_id"] = _digest({
        "repository": repository,
        "component": component.strip(),
        "fingerprint": fingerprint.strip(),
        **occurrence,
    })
    return {
        "repository": repository,
        "component": component.strip(),
        "fingerprint": fingerprint.strip(),
        "severity": severity,
        "classification": classification,
        "occurrence": occurrence,
    }


def normalize_defects(observations: Any) -> dict[str, Any]:
    """Group equivalent observations while retaining every distinct occurrence."""
    if not isinstance(observations, list):
        raise DefectInputError("observations must be an array")
    grouped: dict[str, dict[str, Any]] = {}
    for raw in observations:
        item = normalize_observation(raw)
        identity = {
            "repository": item["repository"],
            "component": item["component"],
            "fingerprint": item["fingerprint"],
        }
        defect_id = "defect-" + _digest(identity)[:24]
        record = grouped.setdefault(defect_id, {
            "defect_id": defect_id,
            **identity,
            "severity": item["severity"],
            "classification": item["classification"],
            "root_cause": "unconfirmed",
            "remediation_authorization": "not_authorized",
            "mutations_performed": 0,
            "occurrences": {},
        })
        if (record["severity"] != item["severity"]
                or record["classification"] != item["classification"]):
            raise DefectInputError(
                f"conflicting severity/classification for defect {defect_id}"
            )
        occurrence = item["occurrence"]
        record["occurrences"][occurrence["occurrence_id"]] = occurrence

    results = []
    for record in grouped.values():
        occurrences = sorted(
            record.pop("occurrences").values(),
            key=lambda occurrence: (
                occurrence["observed_at"], occurrence["revision"],
                occurrence["occurrence_id"],
            ),
        )
        record["occurrences"] = occurrences
        needs_human = (
            record["severity"] == "critical"
            or record["classification"] in HUMAN_REVIEW_CLASSES
        )
        record["triage_state"] = "needs_human_review" if needs_human else "needs_reproduction"
        record["next_step"] = "human_triage" if needs_human else "read_only_reproduction"
        results.append(record)

    results.sort(key=lambda record: record["defect_id"])
    payload = {
        "schema_version": 1,
        "mode": "read_only_triage",
        "mutations_performed": 0,
        "records": results,
    }
    payload["report_sha256"] = _digest(payload)
    return payload


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("observations", type=Path, help="UTF-8 JSON array of observations")
    args = parser.parse_args()
    try:
        data = json.loads(args.observations.read_text(encoding="utf-8"))
        report = normalize_defects(data)
    except (OSError, json.JSONDecodeError, DefectInputError) as exc:
        print(f"fsa-defect-triage: {exc}", file=sys.stderr)
        return 2
    print(json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
