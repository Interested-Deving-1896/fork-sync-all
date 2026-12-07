#!/usr/bin/env python3
"""Read-only Bottleneck Engine over explicitly captured, provider-neutral evidence.

The module performs no network access, loads no credentials, and never mutates
provider state. It ranks only supplied observations; it does not collect them.
"""
from __future__ import annotations

import argparse
import json
import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

SCHEMA_VERSION = "1.0.0"
ALLOWED_TYPES = {
    "queue_saturation", "runner_capacity", "compute_quota", "api_rate_limit",
    "critical_path_wait", "external_dependency", "approval_wait",
    "failure_rework", "flaky_validation", "build_resource_pressure",
    "mirror_lag", "other",
}
FRESHNESS = {"fresh", "stale", "unknown"}
CONFIDENCE = {"low", "medium", "high"}


def _timestamp(value: Any) -> bool:
    if not isinstance(value, str):
        return False
    try:
        datetime.fromisoformat(value.replace("Z", "+00:00"))
        return True
    except ValueError:
        return False


def _severity(score: float) -> str:
    if score >= 85:
        return "critical"
    if score >= 65:
        return "high"
    if score >= 35:
        return "moderate"
    return "low"


def analyze(payload: dict[str, Any], *, now: datetime | None = None) -> dict[str, Any]:
    """Build a report from captured observations, conservatively failing closed."""
    now = now or datetime.now(timezone.utc)
    scope = payload.get("scope")
    window = payload.get("evidence_window")
    observations = payload.get("observations")
    if (not isinstance(scope, dict) or not isinstance(scope.get("kind"), str) or scope.get("kind") not in {"organization", "group", "project", "repository", "workflow", "milestone", "fleet"} or not isinstance(scope.get("id"), str) or not scope["id"].strip()):
        raise ValueError("scope.kind must be supported and scope.id must be non-empty")
    if not isinstance(window, dict) or not _timestamp(window.get("start")) or not _timestamp(window.get("end")):
        raise ValueError("evidence_window.start and end must be ISO-8601 timestamps")
    try:
        window_start = datetime.fromisoformat(window["start"].replace("Z", "+00:00"))
        window_end = datetime.fromisoformat(window["end"].replace("Z", "+00:00"))
        if window_start.tzinfo is None or window_end.tzinfo is None:
            raise ValueError
        if window_start > window_end:
            raise ValueError
        if now.tzinfo is None:
            raise ValueError
    except ValueError:
        raise ValueError("evidence window and analysis time must be timezone-aware, with start <= end") from None
    if not isinstance(observations, list):
        raise ValueError("observations must be an array")

    candidates: list[dict[str, Any]] = []
    limitations: list[str] = []
    eligible: list[tuple[float, dict[str, Any]]] = []
    for index, item in enumerate(observations):
        if not isinstance(item, dict):
            limitations.append(f"observation[{index}] is not an object")
            continue
        kind = item.get("type")
        source = item.get("source")
        observed_at = item.get("observed_at")
        reference = item.get("reference")
        freshness = item.get("freshness", "unknown")
        completeness = item.get("completeness", "unknown")
        score = item.get("impact_score")
        if not isinstance(kind, str) or kind not in ALLOWED_TYPES or not all(isinstance(v, str) and v.strip() for v in (source, reference)):
            limitations.append(f"observation[{index}] lacks a supported type or evidence reference")
            continue
        if not _timestamp(observed_at):
            limitations.append(f"observation[{index}] has an invalid timestamp")
            continue
        if (not isinstance(freshness, str) or freshness not in FRESHNESS or not isinstance(completeness, str) or completeness not in {"complete", "partial", "unknown"}):
            limitations.append(f"observation[{index}] has invalid freshness/completeness metadata")
            continue
        if isinstance(score, bool) or not isinstance(score, (int, float)) or not 0 <= score <= 100:
            limitations.append(f"observation[{index}] impact_score must be between 0 and 100")
            continue
        try:
            stamp = datetime.fromisoformat(observed_at.replace("Z", "+00:00"))
            if stamp.tzinfo is None:
                raise ValueError
        except ValueError:
            limitations.append(f"observation[{index}] timestamp must include a timezone")
            continue
        if freshness != "fresh" or completeness != "complete" or stamp > now:
            limitations.append(f"observation[{index}] excluded from ranking because evidence is stale, incomplete, or future-dated")
            continue
        if stamp < window_start or stamp > window_end:
            limitations.append(f"observation[{index}] excluded from ranking because it falls outside the evidence window")
            continue
        confidence = item.get("confidence", "low")
        if not isinstance(confidence, str) or confidence not in CONFIDENCE:
            confidence = "low"
            limitations.append(f"observation[{index}] confidence was invalid; downgraded to low")
        # Confidence tempers impact; no hidden model or inferred evidence is used.
        multiplier = {"low": 0.5, "medium": 0.75, "high": 1.0}[confidence]
        eligible.append((float(score) * multiplier, item | {"_confidence": confidence}))

    eligible.sort(key=lambda pair: pair[0], reverse=True)
    for rank, (weighted_score, item) in enumerate(eligible, start=1):
        evidence = [{
            "source": item["source"],
            "observed_at": item["observed_at"],
            "reference": item["reference"],
            "summary": str(item.get("summary", "Captured bottleneck observation")),
            "freshness": item.get("freshness", "unknown"),
        }]
        measurements = []
        if isinstance(item.get("measurement"), dict):
            measurement = item["measurement"]
            if all(k in measurement for k in ("name", "value", "unit")):
                measurements.append({
                    "name": str(measurement["name"]),
                    "value": measurement["value"] if isinstance(measurement["value"], (str, int, float, bool)) else str(measurement["value"]),
                    "unit": str(measurement["unit"]),
                    "observed_at": item["observed_at"],
                    "source": item["source"],
                    **({"sample_count": measurement["sample_count"]} if isinstance(measurement.get("sample_count"), int) and not isinstance(measurement.get("sample_count"), bool) and measurement["sample_count"] >= 0 else {}),
                })
        candidates.append({
            "id": f"bottleneck-{rank}",
            "rank": rank,
            "type": item["type"],
            "summary": str(item.get("summary") or f"Observed {item['type']}"),
            "severity": _severity(weighted_score),
            "urgency": "high" if weighted_score >= 65 else "moderate" if weighted_score >= 35 else "low",
            "impact": {"throughput_change_percent": item["throughput_change_percent"]} if isinstance(item.get("throughput_change_percent"), (int, float)) and not isinstance(item.get("throughput_change_percent"), bool) else {},
            "confidence": {
                "level": item["_confidence"],
                "basis": "Explicit confidence supplied with captured evidence; impact score is confidence-weighted.",
                "sample_count": item.get("sample_count", 0) if isinstance(item.get("sample_count", 0), int) and not isinstance(item.get("sample_count", 0), bool) and item.get("sample_count", 0) >= 0 else 0,
            },
            "measurements": measurements,
            "evidence": evidence,
            "affected_scope": [str(x) for x in item.get("affected_scope", []) if isinstance(x, str) or (isinstance(x, int) and not isinstance(x, bool))] if isinstance(item.get("affected_scope", []), list) else [],
            "alternative_explanations": [str(x) for x in item.get("alternative_explanations", []) if isinstance(x, str)] if isinstance(item.get("alternative_explanations", []), list) else [],
            "telemetry_gaps": [str(x) for x in item.get("telemetry_gaps", []) if isinstance(x, str)] if isinstance(item.get("telemetry_gaps", []), list) else [],
            "recommendation": {
                "action": str(item.get("recommendation") or "Review the evidence and validate the suspected constraint before changing operations."),
                "responsible_engine": "operator_review",
                "expected_benefit": "Not estimated; requires validated baseline and controlled experiment.",
                "risk": "unknown",
                "mode": "manual_review",
                "approval_required": True,
            },
            "ranking_factors": {
                "impact": f"Explicit impact score {item.get('impact_score')}/100, confidence-weighted to {weighted_score:.2f}.",
                "confidence": item["_confidence"],
                "critical_path_effect": str(item.get("critical_path_effect", "not measured")),
                "remediation_effort": "not estimated",
                "risk": "unknown; no remediation executed",
            },
        })

    if not observations or not candidates:
        status = "insufficient_evidence"
    elif limitations:
        status = "partial"
    else:
        status = "analyzed"
    return {
        "schema_version": SCHEMA_VERSION,
        "report_id": f"fsa-bottleneck-{uuid.uuid4()}",
        "generated_at": now.astimezone(timezone.utc).isoformat().replace("+00:00", "Z"),
        "scope": {"kind": scope["kind"], "id": scope["id"], **({"label": scope["label"]} if isinstance(scope.get("label"), str) else {})},
        "evidence_window": {k: window[k] for k in ("start", "end", "baseline_start", "baseline_end") if k in window},
        "status": status,
        "candidates": candidates,
        "limitations": limitations,
        "mutations_performed": False,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", help="JSON file containing scope, evidence_window, and captured observations")
    parser.add_argument("--output", help="Write report to this path instead of stdout")
    args = parser.parse_args()
    try:
        payload = json.loads(Path(args.input).read_text(encoding="utf-8"))
        report = analyze(payload)
        rendered = json.dumps(report, indent=2, ensure_ascii=False) + "\n"
        if args.output:
            Path(args.output).write_text(rendered, encoding="utf-8")
        else:
            sys.stdout.write(rendered)
    except (OSError, json.JSONDecodeError, ValueError) as exc:
        print(f"bottleneck-engine: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
