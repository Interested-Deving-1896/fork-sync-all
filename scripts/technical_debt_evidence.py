#!/usr/bin/env python3
"""Validate and normalize a Dependency Risk Audit JSON report as debt evidence.

This adapter is offline and read-only. It emits security signals, not debt
records: a vulnerability is not automatically a technical-debt classification.
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any

SEVERITIES = {"critical", "high", "moderate", "low", "unknown"}


class EvidenceError(ValueError):
    """Raised when source evidence is malformed, stale, or incomplete."""


def _timestamp(value: Any, field: str) -> datetime:
    if not isinstance(value, str) or not value.strip():
        raise EvidenceError(f"{field} must be an ISO-8601 timestamp")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise EvidenceError(f"{field} must be an ISO-8601 timestamp") from exc
    if parsed.tzinfo is None:
        raise EvidenceError(f"{field} must include a timezone")
    return parsed.astimezone(timezone.utc)


def normalize_dependency_report(
    report: Any,
    *,
    source_run_id: str,
    source_revision: str,
    today: date | None = None,
    max_age_days: int = 14,
) -> dict[str, Any]:
    """Validate a report and return provenance-bound, completeness-aware signals."""
    if not isinstance(report, dict) or report.get("schema_version") != 1:
        raise EvidenceError("report must be an object with schema_version: 1")
    if not isinstance(source_run_id, str) or not source_run_id.isdigit():
        raise EvidenceError("source_run_id must be a numeric workflow run ID")
    if not isinstance(source_revision, str) or len(source_revision) != 40 or any(
        char not in "0123456789abcdef" for char in source_revision.lower()
    ):
        raise EvidenceError("source_revision must be a full 40-character commit SHA")
    if isinstance(max_age_days, bool) or not isinstance(max_age_days, int) or max_age_days < 0:
        raise EvidenceError("max_age_days must be a non-negative integer")

    generated = _timestamp(report.get("generated_at"), "generated_at")
    today = today or date.today()
    age_days = (today - generated.date()).days
    if age_days < 0:
        raise EvidenceError("generated_at is in the future")
    if age_days > max_age_days:
        freshness = "stale"
    else:
        freshness = "fresh"

    inventory = report.get("inventory")
    coverage = report.get("coverage")
    alerts = report.get("alerts")
    exempt_alerts = report.get("exempt_alerts")
    if not isinstance(inventory, dict) or not inventory:
        raise EvidenceError("inventory must be a non-empty namespace/count object")
    if not isinstance(coverage, dict):
        raise EvidenceError("coverage must be an object")
    if not isinstance(alerts, list) or not isinstance(exempt_alerts, list):
        raise EvidenceError("alerts and exempt_alerts must be arrays")

    coverage_states: dict[str, dict[str, Any]] = {}
    complete = True
    for namespace, count in inventory.items():
        if not isinstance(namespace, str) or not namespace.strip():
            raise EvidenceError("inventory namespace names must be non-empty strings")
        if isinstance(count, bool) or not isinstance(count, int) or count < 0:
            raise EvidenceError(f"inventory count for {namespace} must be non-negative")
        details = coverage.get(namespace)
        if not isinstance(details, dict):
            complete = False
            coverage_states[namespace] = {"state": "unknown", "reason": "coverage metadata absent"}
            continue
        mode = details.get("mode")
        if mode == "organization-aggregate":
            coverage_states[namespace] = {"state": "complete", "mode": mode}
        elif mode == "admitted-projects":
            expected = details.get("projects")
            enabled = details.get("enabled")
            disabled = details.get("disabled")
            unavailable = details.get("unavailable")
            values = (expected, enabled, disabled, unavailable)
            if any(isinstance(v, bool) or not isinstance(v, int) or v < 0 for v in values):
                raise EvidenceError(f"invalid admitted-project coverage counts for {namespace}")
            if enabled + disabled + unavailable != expected:
                raise EvidenceError(f"coverage counts do not reconcile for {namespace}")
            state = "complete" if unavailable == 0 else "partial"
            if state != "complete":
                complete = False
            coverage_states[namespace] = {
                "state": state, "mode": mode, "projects": expected,
                "enabled": enabled, "disabled": disabled, "unavailable": unavailable,
            }
        else:
            complete = False
            coverage_states[namespace] = {
                "state": "unknown", "reason": "unsupported or missing coverage mode"
            }

    signals: list[dict[str, Any]] = []
    seen: set[tuple[str, str, int]] = set()
    observed_by_namespace = {namespace: 0 for namespace in inventory}
    for is_exempt, source_alerts in ((False, alerts), (True, exempt_alerts)):
        for index, alert in enumerate(source_alerts):
            if not isinstance(alert, dict):
                raise EvidenceError(f"alert evidence[{index}] must be an object")
            namespace = alert.get("namespace")
            repository = alert.get("repository")
            number = alert.get("number")
            severity = alert.get("severity")
            if not isinstance(namespace, str) or namespace not in inventory:
                raise EvidenceError(f"alerts[{index}] has an unknown namespace")
            if not isinstance(repository, str) or "/" not in repository:
                raise EvidenceError(f"alerts[{index}] has an invalid repository identity")
            if isinstance(number, bool) or not isinstance(number, int) or number < 1:
                raise EvidenceError(f"alerts[{index}] has an invalid alert number")
            if severity not in SEVERITIES:
                raise EvidenceError(f"alerts[{index}] has an unsupported severity")
            identity = (namespace, repository, number)
            if identity in seen:
                raise EvidenceError(f"duplicate Dependabot alert identity: {identity}")
            seen.add(identity)
            observed_by_namespace[namespace] += 1
            signals.append({
                "id": f"dependabot:{namespace}:{repository}:{number}",
                "kind": "dependency-vulnerability",
                "namespace": namespace,
                "repository": repository,
                "source_alert_number": number,
                "severity": severity,
                "package": alert.get("package", "unknown"),
                "ecosystem": alert.get("ecosystem", "unknown"),
                "manifest": alert.get("manifest", "unknown"),
                "summary": alert.get("summary", ""),
                "source_url": alert.get("url", ""),
                "created_at": alert.get("created_at"),
                "classification": "security-evidence-not-automatically-technical-debt",
                "policy_exception": is_exempt,
            })

    for namespace, expected_count in inventory.items():
        if observed_by_namespace[namespace] != expected_count:
            raise EvidenceError(
                f"alert totals do not reconcile with inventory for {namespace}: "
                f"expected {expected_count}, observed {observed_by_namespace[namespace]}"
            )

    if freshness != "fresh":
        complete = False
    return {
        "schema_version": 1,
        "adapter": "dependency-risk-audit",
        "source": {
            "workflow_run_id": source_run_id,
            "commit_sha": source_revision.lower(),
            "generated_at": generated.isoformat(),
            "age_days": age_days,
            "freshness": freshness,
        },
        "coverage": coverage_states,
        "coverage_complete": complete,
        "signal_count": len(signals),
        "signals": sorted(signals, key=lambda item: item["id"]),
        "technical_debt_records_created": 0,
        "limitations": [
            "Signals are not automatically classified as technical debt.",
            "An empty alert list is not evidence of zero technical debt.",
            "Partial, unknown, or stale source coverage must remain visible.",
        ],
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("report", type=Path, help="Dependency Risk Audit JSON artifact")
    parser.add_argument("--source-run-id", required=True)
    parser.add_argument("--source-revision", required=True)
    parser.add_argument("--max-age-days", type=int, default=14)
    args = parser.parse_args(argv)
    try:
        report = json.loads(args.report.read_text(encoding="utf-8"))
        result = normalize_dependency_report(
            report, source_run_id=args.source_run_id,
            source_revision=args.source_revision, max_age_days=args.max_age_days,
        )
    except (OSError, json.JSONDecodeError, EvidenceError) as exc:
        print(f"technical-debt-evidence: invalid source evidence: {exc}", file=sys.stderr)
        return 2
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
