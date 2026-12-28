#!/usr/bin/env python3
"""Offline, read-only normalizer for FSA platform quota and reliability evidence.

This first engine core deliberately consumes supplied JSON fixtures/snapshots.
It performs no network requests and cannot mutate providers, runners, pipelines,
credentials, branches, or quotas.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


RESOURCE_CLASSES = {
    "api_primary", "api_secondary", "api_per_minute", "api_concurrency",
    "ci_compute_minutes", "ci_job_concurrency", "ci_queue_capacity",
    "runner_capacity", "runner_availability", "runner_registration",
    "artifact_storage", "package_storage", "bandwidth",
}

FAILURE_GUIDANCE = {
    "ci_quota_exceeded": (
        "critical", "ci_compute_quota_exhausted",
        ["attribute_compute_usage_by_project_and_job",
         "wait_for_provider_compute_window_or_quota_replenishment",
         "evaluate_an_authorized_isolated_self_hosted_runner",
         "reduce_duplicate_or_unnecessary_jobs_without_skipping_required_gates"],
    ),
    "api_quota_exceeded": (
        "critical", "api_rate_limit_exhausted",
        ["honor_retry_after_and_provider_reset_timestamp",
         "apply_bounded_backoff_with_jitter",
         "cache_batch_and_deduplicate_reads"],
    ),
    "runner_unavailable": (
        "high", "runner_capacity_or_availability",
        ["inspect_runner_health_tags_capacity_and_last_contact",
         "preserve_queued_jobs_until_an_authorized_capacity_plan_exists"],
    ),
    "provider_outage": (
        "critical", "provider_service_outage",
        ["verify_provider_status_and_api_reachability",
         "pause_retry_storms_and_preserve_evidence"],
    ),
    "crash": (
        "high", "platform_or_job_crash",
        ["preserve_logs_exit_code_and_exact_commit",
         "group_by_stable_error_fingerprint",
         "reproduce_in_an_isolated_disposable_environment"],
    ),
    "ci_failure": (
        "medium", "ci_job_failure",
        ["preserve_job_logs_and_exact_head_sha",
         "classify_as_code_test_infrastructure_or_provider_failure"],
    ),
    "blocker": (
        "high", "workflow_or_platform_blocker",
        ["identify_blocking_dependency_and_owner",
         "record_evidence_and_required_authorization"],
    ),
}


def parse_observed_at(value: Any) -> float | None:
    if not isinstance(value, str) or not value.strip():
        return None
    try:
        parsed = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
        if parsed.tzinfo is None:
            return None
        return parsed.timestamp()
    except ValueError:
        return None


def valid_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def fingerprint(parts: list[str]) -> str:
    payload = "|".join(str(part).strip().lower() for part in parts)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:20]


def common_evidence(observation: dict[str, Any], observed_at: float | None) -> dict[str, Any]:
    return {
        "platform": observation.get("platform", "unknown"),
        "namespace": observation.get("namespace", "unknown"),
        "project": observation.get("project"),
        "source_reference": observation.get("source_reference"),
        "observed_at": observation.get("observed_at"),
        "observed_epoch": observed_at,
        "confidence": observation.get("confidence", "unverified"),
        "provider_native_id": observation.get("provider_native_id"),
    }


def assess_quota(observation: dict[str, Any], now_epoch: float, freshness_seconds: int) -> dict[str, Any]:
    resource = observation.get("resource", "unknown")
    observed_at = parse_observed_at(observation.get("observed_at"))
    evidence = common_evidence(observation, observed_at)
    base = {
        "kind": "quota",
        "resource": resource,
        "unit": observation.get("unit"),
        "window": observation.get("window"),
        "reset_at": observation.get("reset_at"),
        "evidence": evidence,
    }

    limit = observation.get("limit")
    remaining = observation.get("remaining")
    used = observation.get("used")
    if remaining is None and valid_number(limit) and valid_number(used):
        remaining = limit - used

    reason = None
    if not isinstance(resource, str) or resource not in RESOURCE_CLASSES:
        reason = "unsupported_or_unknown_resource_class"
    elif observed_at is None:
        reason = "missing_or_invalid_observation_timestamp"
    elif observed_at > now_epoch + 60:
        reason = "observation_timestamp_is_in_the_future"
    elif now_epoch - observed_at > freshness_seconds:
        reason = "observation_is_stale"
    elif not valid_number(limit) or not valid_number(remaining) or limit <= 0:
        reason = "missing_or_invalid_quota_values"
    elif remaining < 0 or remaining > limit:
        reason = "quota_values_out_of_range"

    if reason:
        base.update({
            "status": "unknown",
            "severity": "unknown",
            "reason": reason,
            "recommendations": ["collect_a_fresh_valid_provider_quota_snapshot"],
        })
        base["incident_id"] = fingerprint([
            evidence["platform"], evidence["namespace"], str(resource), reason,
        ])
        return base

    percent = round((remaining / limit) * 100, 2)
    if remaining == 0:
        status, severity = "exhausted", "critical"
    elif percent < 10:
        status, severity = "critical", "critical"
    elif percent < 25:
        status, severity = "warning", "high"
    else:
        status, severity = "healthy", "none"

    recommendations = []
    if status != "healthy":
        recommendations = [
            "honor_provider_reset_or_retry_after_before_retrying",
            "reduce_duplicate_reads_and_unnecessary_ci_work",
            "retain_reserved_capacity_for_critical_recovery",
        ]
        if resource == "ci_compute_minutes" and status == "exhausted":
            recommendations.insert(2, "evaluate_an_authorized_isolated_self_hosted_runner")

    base.update({
        "status": status,
        "severity": severity,
        "limit": limit,
        "used": observation.get("used", limit - remaining),
        "remaining": remaining,
        "percent_remaining": percent,
        "recommendations": recommendations,
    })
    if status != "healthy":
        base["incident_id"] = fingerprint([
            evidence["platform"], evidence["namespace"], str(resource), str(observation.get("window", "")),
        ])
    return base


def assess_failure(observation: dict[str, Any], now_epoch: float, freshness_seconds: int) -> dict[str, Any]:
    failure_class = observation.get("failure_class", "unknown")
    if not isinstance(failure_class, str):
        failure_class = "unknown"
    observed_at = parse_observed_at(observation.get("observed_at"))
    evidence = common_evidence(observation, observed_at)
    timestamp_issue = None
    if observed_at is None:
        timestamp_issue = "missing_or_invalid_observation_timestamp"
    elif observed_at > now_epoch + 60:
        timestamp_issue = "observation_timestamp_is_in_the_future"
    elif now_epoch - observed_at > freshness_seconds:
        timestamp_issue = "observation_is_stale"

    guidance = FAILURE_GUIDANCE.get(failure_class)
    if timestamp_issue:
        severity, category, recommendations = (
            "unknown", "unverified_failure_event",
            ["collect_fresh_failure_evidence_before_triage_or_remediation"],
        )
        status = "unknown"
    elif guidance:
        severity, category, recommendations = guidance
        status = "detected"
    else:
        severity, category, recommendations = (
            "unknown", "unclassified_platform_failure",
            ["preserve_raw_error_logs_and_provider_status",
             "classify_failure_before_attempting_remediation"],
        )
        status = "unknown"
    base = {
        "kind": "failure",
        "status": status,
        "severity": severity,
        "failure_class": failure_class,
        "category": category,
        "reason": timestamp_issue,
        "provider_error_code": observation.get("provider_error_code"),
        "pipeline_id": observation.get("pipeline_id"),
        "job_id": observation.get("job_id"),
        "runner_id": observation.get("runner_id"),
        "commit_sha": observation.get("commit_sha"),
        "error_fingerprint": observation.get("error_fingerprint"),
        "evidence": evidence,
        "recommendations": recommendations,
    }
    base["incident_id"] = fingerprint([
        evidence["platform"], evidence["namespace"], str(failure_class),
        str(observation.get("provider_error_code", "")),
        str(observation.get("error_fingerprint", "")),
    ])
    return base


def assess(observation: Any, now_epoch: float, freshness_seconds: int) -> dict[str, Any]:
    if not isinstance(observation, dict):
        return {
            "kind": "unknown", "status": "unknown", "severity": "unknown",
            "reason": "observation_must_be_an_object",
            "recommendations": ["preserve_input_and_collect_a_valid_observation"],
        }
    if observation.get("kind") == "quota" or "resource" in observation:
        return assess_quota(observation, now_epoch, freshness_seconds)
    if observation.get("kind") == "failure" or "failure_class" in observation:
        return assess_failure(observation, now_epoch, freshness_seconds)
    return {
        "kind": "unknown", "status": "unknown", "severity": "unknown",
        "reason": "unrecognized_observation_kind",
        "evidence": common_evidence(observation, parse_observed_at(observation.get("observed_at"))),
        "recommendations": ["preserve_raw_evidence_and_add_a_provider_adapter_mapping"],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", required=True, help="JSON file containing an observations array")
    parser.add_argument("--now-epoch", type=float, default=None, help="Override current epoch for deterministic offline tests")
    parser.add_argument("--freshness-seconds", type=int, default=900)
    args = parser.parse_args()
    if args.freshness_seconds < 1:
        parser.error("--freshness-seconds must be positive")

    try:
        payload = json.loads(Path(args.input).read_text(encoding="utf-8"))
        if not isinstance(payload, dict) or not isinstance(payload.get("observations"), list):
            raise ValueError("input must be an object with an observations array")
    except (OSError, json.JSONDecodeError, ValueError) as exc:
        print(json.dumps({"ok": False, "error": str(exc)}), file=sys.stderr)
        return 2

    now_epoch = args.now_epoch if args.now_epoch is not None else time.time()
    assessments = [assess(item, now_epoch, args.freshness_seconds) for item in payload["observations"]]
    incidents = [item for item in assessments if item.get("status") not in ("healthy",)]
    print(json.dumps({
        "ok": True,
        "mode": "observe_only",
        "mutations_performed": False,
        "assessments": assessments,
        "incidents": incidents,
        "summary": {
            "observations": len(assessments),
            "incidents": len(incidents),
            "unknown": sum(item.get("status") == "unknown" for item in assessments),
            "quota_exhausted": sum(item.get("status") == "exhausted" for item in assessments),
        },
    }, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
