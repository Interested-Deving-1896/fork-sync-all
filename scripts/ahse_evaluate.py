#!/usr/bin/env python3
"""Deterministic, offline, read-only evaluator for AHSE evidence bundles.

The evaluator never contacts a provider, reads credentials, or performs mutations.
All evaluation time and evidence are supplied by the caller so identical inputs
produce byte-for-byte identical JSON output.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

SCHEMA_VERSION = 1
SHA_RE = re.compile(r"^(?:[0-9a-f]{40}|[0-9a-f]{64})$")
IDENTIFIER_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:/#-]{0,199}$")
SECRET_LIKE_RE = re.compile(r"(?i)(?:gh[pousr]_|github_pat_|glpat-|xox[baprs]-|AKIA[0-9A-Z]{16}|sk-[A-Za-z0-9]{20,})")
EVIDENCE_STATUSES = {
    "pass", "fail", "unknown", "inaccessible", "unsupported", "not_applicable"
}
CONTROL_CATALOG = {
    "workflow.permissions.least-privilege": {
        "title": "Workflow permissions are least-privilege",
        "severity": "high",
        "freshness_seconds": 604800,
    },
    "workflow.actions.immutable-pins": {
        "title": "Third-party workflow actions use immutable pins",
        "severity": "high",
        "freshness_seconds": 604800,
    },
    "credentials.redaction-coverage": {
        "title": "Secret-bearing outputs have redaction coverage",
        "severity": "critical",
        "freshness_seconds": 604800,
    },
    "mutation.writer-coverage": {
        "title": "Mutation writers are inventoried and boundary-gated",
        "severity": "critical",
        "freshness_seconds": 86400,
    },
    "mutation.dry-run-dominance": {
        "title": "Dry-run and exact-target safeguards dominate mutation paths",
        "severity": "critical",
        "freshness_seconds": 86400,
    },
    "repository.protection-evidence": {
        "title": "Repository protection and review controls are evidenced",
        "severity": "high",
        "freshness_seconds": 604800,
    },
    "supply-chain.provenance": {
        "title": "Dependencies and artifacts have provenance evidence",
        "severity": "high",
        "freshness_seconds": 604800,
    },
    "resilience.postcondition-verification": {
        "title": "Operations have postcondition and recovery evidence",
        "severity": "high",
        "freshness_seconds": 86400,
    },
}


class InputError(ValueError):
    """Raised for malformed or ambiguous input bundles."""


def _parse_time(value: Any, field: str) -> datetime:
    if not isinstance(value, str) or not value.strip():
        raise InputError(f"{field} must be a non-empty ISO-8601 timestamp")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise InputError(f"{field} is not a valid ISO-8601 timestamp") from exc
    if parsed.tzinfo is None:
        raise InputError(f"{field} must include a timezone")
    return parsed.astimezone(timezone.utc)


def _identifier(value: Any, field: str) -> str:
    if (not isinstance(value, str) or not IDENTIFIER_RE.fullmatch(value)
            or SECRET_LIKE_RE.search(value)):
        raise InputError(f"{field} must be a bounded, non-secret identifier")
    return value


def _stable_id(target: dict[str, str], control_id: str, status: str,
               evidence_refs: list[str]) -> str:
    payload = {
        "target": target,
        "control_id": control_id,
        "status": status,
        "evidence_refs": sorted(evidence_refs),
    }
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"))
    return "ahse-" + hashlib.sha256(canonical.encode("utf-8")).hexdigest()[:20]


def evaluate(bundle: Any) -> dict[str, Any]:
    """Evaluate a caller-supplied evidence bundle without external side effects."""
    if not isinstance(bundle, dict):
        raise InputError("bundle must be a JSON object")
    if set(bundle) != {"schema_version", "target", "evaluation_time", "evidence"}:
        raise InputError("bundle must contain exactly schema_version, target, evaluation_time, evidence")
    if type(bundle["schema_version"]) is not int or bundle["schema_version"] != SCHEMA_VERSION:
        raise InputError("unsupported AHSE evidence bundle schema_version")

    target_in = bundle["target"]
    if not isinstance(target_in, dict) or set(target_in) != {
        "provider", "repository", "ref", "commit_sha"
    }:
        raise InputError("target must contain provider, repository, ref, and commit_sha")
    target = {
        "provider": _identifier(target_in["provider"], "target.provider"),
        "repository": _identifier(target_in["repository"], "target.repository"),
        "ref": _identifier(target_in["ref"], "target.ref"),
        "commit_sha": target_in["commit_sha"],
    }
    if not isinstance(target["commit_sha"], str) or not SHA_RE.fullmatch(target["commit_sha"]):
        raise InputError("target.commit_sha must be a full 40- or 64-character lowercase SHA")

    evaluation_time = _parse_time(bundle["evaluation_time"], "evaluation_time")
    evidence = bundle["evidence"]
    if not isinstance(evidence, list):
        raise InputError("evidence must be an array")

    grouped: dict[str, list[dict[str, Any]]] = {key: [] for key in CONTROL_CATALOG}
    for index, item in enumerate(evidence):
        prefix = f"evidence[{index}]"
        if not isinstance(item, dict) or set(item) - {
            "control_id", "status", "observed_at", "provider", "repository",
            "ref", "commit_sha", "evidence_ref", "justification_ref"
        }:
            raise InputError(f"{prefix} has an invalid shape")
        required = {
            "control_id", "status", "observed_at", "provider", "repository",
            "ref", "commit_sha", "evidence_ref"
        }
        if not required <= set(item):
            raise InputError(f"{prefix} is missing required fields")
        control_id = item["control_id"]
        if not isinstance(control_id, str) or control_id not in CONTROL_CATALOG:
            raise InputError(f"{prefix} references an unknown control_id")
        if not isinstance(item["status"], str) or item["status"] not in EVIDENCE_STATUSES:
            raise InputError(f"{prefix}.status is invalid")
        if item["provider"] != target["provider"] or item["repository"] != target["repository"]:
            raise InputError(f"{prefix} target identity does not match the bundle")
        if item["ref"] != target["ref"] or item["commit_sha"] != target["commit_sha"]:
            raise InputError(f"{prefix} revision does not match the exact target")
        observed_at = _parse_time(item["observed_at"], f"{prefix}.observed_at")
        evidence_ref = _identifier(item["evidence_ref"], f"{prefix}.evidence_ref")
        if item["status"] == "not_applicable":
            if not isinstance(item.get("justification_ref"), str):
                raise InputError(f"{prefix} not_applicable requires justification_ref")
            _identifier(item["justification_ref"], f"{prefix}.justification_ref")
        elif "justification_ref" in item:
            raise InputError(f"{prefix}.justification_ref is only valid for not_applicable")
        grouped[control_id].append({
            "status": item["status"],
            "observed_at": observed_at,
            "evidence_ref": evidence_ref,
            "justification_ref": item.get("justification_ref"),
        })

    results: list[dict[str, Any]] = []
    findings: list[dict[str, Any]] = []
    for control_id in sorted(CONTROL_CATALOG):
        control = CONTROL_CATALOG[control_id]
        observations = grouped[control_id]
        refs = sorted(item["evidence_ref"] for item in observations)
        status = "unknown"
        reason = "missing_evidence"
        if len(observations) > 1:
            status, reason = "unknown", "duplicate_or_conflicting_observations"
        elif observations:
            item = observations[0]
            age = (evaluation_time - item["observed_at"]).total_seconds()
            if age < -300:
                status, reason = "stale", "observation_from_future"
            elif age > control["freshness_seconds"]:
                status, reason = "stale", "evidence_expired"
            else:
                status = item["status"]
                reason = None if status in {"pass", "not_applicable"} else "evidence_reports_" + status
        result = {
            "control_id": control_id,
            "title": control["title"],
            "severity": control["severity"],
            "status": status,
            "reason": reason,
            "evidence_refs": refs,
        }
        results.append(result)
        if status not in {"pass", "not_applicable"}:
            findings.append({
                "finding_id": _stable_id(target, control_id, status, refs),
                "control_id": control_id,
                "severity": control["severity"],
                "status": status,
                "reason": reason,
                "evidence_refs": refs,
            })

    counts = {status: sum(1 for row in results if row["status"] == status)
              for status in ("pass", "fail", "unknown", "inaccessible",
                             "stale", "unsupported", "not_applicable")}
    return {
        "schema_version": SCHEMA_VERSION,
        "engine": "agnostic-hardening-safeguards",
        "mode": "offline_read_only",
        "target": target,
        "evaluation_time": evaluation_time.isoformat().replace("+00:00", "Z"),
        "summary": {
            "controls_total": len(results),
            "controls_passed": counts["pass"],
            "findings": len(findings),
            "controls_failed": counts["fail"],
            "unknown": counts["unknown"],
            "inaccessible": counts["inaccessible"],
            "stale": counts["stale"],
            "unsupported": counts["unsupported"],
            "not_applicable": counts["not_applicable"],
            "ready": all(row["status"] in {"pass", "not_applicable"} for row in results),
        },
        "controls": results,
        "findings": findings,
        "side_effects": [],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", required=True, help="path to a version-1 JSON evidence bundle")
    parser.add_argument("--output", help="optional output path; stdout when omitted")
    args = parser.parse_args()
    try:
        bundle = json.loads(Path(args.input).read_text(encoding="utf-8"))
        report = evaluate(bundle)
    except (OSError, json.JSONDecodeError, InputError) as exc:
        print(f"AHSE input error: {exc}", file=sys.stderr)
        return 2
    rendered = json.dumps(report, indent=2, sort_keys=True) + "\n"
    if args.output:
        Path(args.output).write_text(rendered, encoding="utf-8")
    else:
        sys.stdout.write(rendered)
    return 0 if report["summary"]["ready"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
