#!/usr/bin/env python3
"""Read-only provider-neutral CI failure evidence normalizer and classifier."""
from __future__ import annotations
import argparse, hashlib, json, re, sys
from collections import Counter
from pathlib import Path
from typing import Any

SECRET_PATTERNS = [
    re.compile(r"(?i)(authorization\\s*:\\s*bearer\\s+)[^\\s,;]+"),
    re.compile(r"(?i)(token|password|passwd|secret|api[_-]?key)(\\s*[=:]\\s*)['\\"]?[^\\s'\\"]+"),
    re.compile(r"(?i)gh[pousr]_[A-Za-z0-9]{20,}"),
    re.compile(r"(?i)github_pat_[A-Za-z0-9_]{20,}"),
    re.compile(r"(?i)glpat-[A-Za-z0-9_-]{16,}"),
    re.compile(r"(?i)xox[baprs]-[A-Za-z0-9-]{10,}"),
    re.compile(r"(?i)AKIA[0-9A-Z]{16}"),
    re.compile(r"(?i)(aws_secret_access_key\\s*[=:]\\s*)[A-Za-z0-9/+=]{32,}"),
    re.compile(r"(?i)eyJ[A-Za-z0-9_-]{8,}\\.[A-Za-z0-9_-]{8,}\\.[A-Za-z0-9_-]{8,}"),
    re.compile(r"(?is)-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----.*?-----END (?:RSA |EC |OPENSSH )?PRIVATE KEY-----"),
]
CLASSIFIERS = [
    ("permissions_or_secrets", r"(?i)(permission denied|resource not accessible|not authorized|unauthorized|forbidden|secret .*not found|token .*invalid|401|403)"),
    ("quota_or_rate_limit", r"(?i)(rate.?limit|quota exceeded|too many requests|secondary rate limit|429)"),
    ("dependency_or_toolchain", r"(?i)(could not resolve|dependency resolution|package .*not found|npm err|pip install|cargo .*failed|toolchain|unsupported .*version)"),
    ("runner_or_provider", r"(?i)(runner.*(offline|unavailable|lost)|no runner|system failure|provider outage|service unavailable|502|503|504)"),
    ("timeout_or_cancellation", r"(?i)(timed? out|timeout|canceled|cancelled|exceeded.*time limit)"),
    ("test_or_source_regression", r"(?i)(assertionerror|assertion failed|test failed|tests? .*failed|compilation failed|syntaxerror|typeerror|segmentation fault|exit code [1-9])"),
    ("external_dependency", r"(?i)(connection refused|connection reset|could not connect|tls handshake|temporary failure in name resolution|external service)"),
    ("workflow_configuration", r"(?i)(invalid workflow|yaml.*(parse|syntax)|unknown key|invalid configuration|workflow.*not found|action .*not found)"),
]

def redact(value: Any) -> Any:
    if isinstance(value, dict): return {str(k): redact(v) for k, v in value.items()}
    if isinstance(value, list): return [redact(v) for v in value]
    if not isinstance(value, str): return value
    result = value
    for pattern in SECRET_PATTERNS:
        if pattern.groups >= 2:
            result = pattern.sub(lambda m: (m.group(1) or "") + (m.group(2) or "") + "[REDACTED]", result)
        elif pattern.groups == 1:
            result = pattern.sub(lambda m: (m.group(1) or "") + "[REDACTED]", result)
        else:
            result = pattern.sub("[REDACTED]", result)
    return result

def classify(record: dict[str, Any]) -> tuple[str, float, str]:
    status = str(record.get("status") or "").strip().lower()
    conclusion = str(record.get("conclusion") or "").strip().lower()
    known_success = {"success", "successful"}
    known_failure = {"failure", "failed"}
    not_final = {"queued", "in_progress", "pending", "manual", "waiting", "requested"}
    not_verified = {"skipped", "neutral", "action_required", "stale", "unknown", ""}
    cancelled = {"cancelled", "canceled", "cancelled_by_user", "timed_out"}
    if status in not_final or conclusion in not_final:
        return "not_verified", 1.0, "provider_state_not_final"
    if status in cancelled or conclusion in cancelled:
        return "timeout_or_cancellation", 0.95, "provider_state_cancellation"
    if status in not_verified or conclusion in not_verified:
        # An explicit failure still remains a failure even if one field is absent.
        if status not in known_failure and conclusion not in known_failure:
            return "not_verified", 1.0, "provider_state_missing_or_unrecognized"
    text = " ".join(str(record.get(k) or "") for k in ("failure_message", "logs_excerpt", "job_name", "step_name"))
    for category, expression in CLASSIFIERS:
        if re.search(expression, text): return category, 0.85, "deterministic_signature"
    if conclusion in known_failure or status in known_failure:
        return "unknown_or_mixed", 0.35, "failure_without_recognized_signature"
    if conclusion in known_success or status in known_success:
        return "not_a_failure", 1.0, "provider_state_success"
    return "not_verified", 1.0, "no_explicit_terminal_result"

def normalize_record(raw: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(raw, dict): raise ValueError("each record must be a JSON object")
    provider = str(raw.get("provider") or "unknown").lower()
    if provider not in {"github", "gitlab", "unknown"}: raise ValueError(f"unsupported provider: {provider}")
    transport = str(raw.get("transport_status") or "available").lower()
    if transport not in {"available", "partial", "unavailable"}: raise ValueError(f"invalid transport_status: {transport}")
    result = {
        "provider": provider, "project": str(raw.get("project") or "unknown"),
        "pipeline_id": str(raw.get("pipeline_id") or ""), "job_id": str(raw.get("job_id") or ""),
        "commit_sha": str(raw.get("commit_sha") or ""), "ref": str(raw.get("ref") or ""),
        "status": str(raw.get("status") or "unknown").lower(),
        "conclusion": str(raw.get("conclusion") or "").lower(),
        "job_name": str(raw.get("job_name") or raw.get("name") or ""),
        "step_name": str(raw.get("step_name") or ""), "failure_message": str(raw.get("failure_message") or ""),
        "logs_excerpt": str(raw.get("logs_excerpt") or ""), "transport_status": transport,
        "evidence_complete": bool(raw.get("evidence_complete", transport == "available")),
        "source_url": str(raw.get("source_url") or ""), "observed_at": str(raw.get("observed_at") or ""),
    }
    result = redact(result)
    category, confidence, basis = classify(result)
    result.update(failure_class=category, classification_confidence=confidence, classification_basis=basis)
    result["evidence_state"] = "unavailable" if transport == "unavailable" else (
        "incomplete" if transport == "partial" or not result["evidence_complete"] else "complete")
    if transport == "unavailable":
        result.update(failure_class="evidence_collection_failure", classification_confidence=1.0,
                      classification_basis="provider_transport_unavailable")
    return result

def incident_key(record: dict[str, Any]) -> str:
    identity = "|".join((record["provider"], record["project"], record["commit_sha"],
        record["job_name"], record["failure_class"],
        re.sub(r"\\s+", " ", record["failure_message"].strip().lower())[:240]))
    return hashlib.sha256(identity.encode()).hexdigest()[:20]

def audit(payload: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(payload, dict) or not isinstance(payload.get("records"), list):
        raise ValueError("input must be an object containing a records array")
    records = [normalize_record(item) for item in payload["records"]]
    incidents: dict[str, list[dict[str, Any]]] = {}
    for record in records:
        key = incident_key(record); incidents.setdefault(key, []).append(record); record["incident_id"] = key
    counts = Counter(r["failure_class"] for r in records)
    evidence = Counter(r["evidence_state"] for r in records)
    return {
        "schema_version": "1.0.0", "engine": "ci-failure-audit-resolver",
        "mode": "read_only_audit", "mutation_performed": False,
        "summary": {"records": len(records),
            "failures_or_collection_errors": sum(r["failure_class"] not in {"not_a_failure", "not_verified"} for r in records),
            "distinct_incidents": len(incidents), "failure_classes": dict(sorted(counts.items())),
            "evidence_states": dict(sorted(evidence.items()))},
        "incidents": [{"incident_id": k, "occurrences": len(v), "records": v} for k, v in sorted(incidents.items())],
        "records": records,
        "remediation": {"status": "not_attempted",
            "reason": "Read-only phase; remediation must use Defect Resolver, Patching & Dry-Run, and Global Authorization Gate."},
    }

def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", nargs="?", default="-")
    parser.add_argument("--output")
    args = parser.parse_args()
    try:
        raw = sys.stdin.read() if args.input == "-" else Path(args.input).read_text(encoding="utf-8")
        rendered = json.dumps(audit(json.loads(raw)), indent=2, sort_keys=True) + "\\n"
        if args.output: Path(args.output).write_text(rendered, encoding="utf-8")
        else: sys.stdout.write(rendered)
    except (OSError, json.JSONDecodeError, ValueError) as exc:
        print(f"ci-failure-audit: {exc}", file=sys.stderr); return 2
    return 0

if __name__ == "__main__": raise SystemExit(main())
