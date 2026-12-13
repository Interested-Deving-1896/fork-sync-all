#!/usr/bin/env python3
"""Build read-only human review packets and consolidate AI review reports."""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path
from typing import Any


class HandoffError(ValueError):
    """Invalid, stale, or contradictory review-handoff evidence."""


def _digest(value: dict[str, Any]) -> str:
    raw = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _required(mapping: dict[str, Any], key: str, label: str) -> Any:
    value = mapping.get(key)
    if value is None or value == "":
        raise HandoffError(f"{label}.{key} is required")
    return value


def _full_hex(value: Any, length: int, label: str) -> str:
    if not isinstance(value, str) or len(value) != length or any(ch not in "0123456789abcdefABCDEF" for ch in value):
        raise HandoffError(f"{label} must be a full {length}-character hexadecimal digest")
    return value.lower()


def build_human_packet(source: dict[str, Any]) -> dict[str, Any]:
    verdict = _required(source, "amrve_report", "input")
    pr = _required(source, "pull_request", "input")
    if verdict.get("read_only") is not True or verdict.get("authorization_granted") is not False:
        raise HandoffError("AMRVE report must explicitly be read-only and non-authorizing")
    if verdict.get("merge_performed") is not False:
        raise HandoffError("AMRVE report must explicitly state that no merge was performed")
    result = next((item for item in verdict.get("pull_requests", [])
                   if item.get("repository") == pr.get("repository")
                   and item.get("number") == pr.get("number")), None)
    if result is None:
        raise HandoffError("AMRVE report does not contain the requested pull request")
    expected_head = _full_hex(_required(pr, "head_sha", "pull_request"), 40, "pull_request.head_sha")
    expected_base = _full_hex(_required(pr, "base_sha", "pull_request"), 40, "pull_request.base_sha")
    if _full_hex(result.get("head_sha"), 40, "AMRVE.head_sha") != expected_head:
        raise HandoffError("PR head changed since the AMRVE assessment; regenerate evidence")
    if _full_hex(result.get("base_sha"), 40, "AMRVE.base_sha") != expected_base:
        raise HandoffError("PR base changed since the AMRVE assessment; regenerate evidence")
    files = pr.get("changed_files")
    if not isinstance(files, list):
        raise HandoffError("pull_request.changed_files must be a complete array")
    evidence = source.get("evidence", {})
    packet = {
        "schema_version": 1,
        "packet_type": "human_merge_review",
        "repository": pr["repository"],
        "pull_request": pr["number"],
        "url": pr.get("url"),
        "base_sha": pr["base_sha"],
        "head_sha": pr["head_sha"],
        "amrve_assessment_id": verdict.get("assessment_id"),
        "amrve_report_sha256": verdict.get("sha256"),
        "amrve_verdict": result["verdict"],
        "blockers": list(result.get("blockers", [])),
        "missing_evidence": list(result.get("missing_evidence", [])),
        "changed_files": sorted(set(files)),
        "checks": evidence.get("checks", []),
        "reviews": evidence.get("reviews", {}),
        "policy": evidence.get("policy", {"status": "unknown"}),
        "dependencies": evidence.get("dependencies", []),
        "risk_prompts": source.get("risk_prompts", [
            "Correctness and regression risk", "Security and trust-boundary impact",
            "API/schema compatibility", "Data-loss or migration risk",
            "Reliability and operational impact", "Test coverage and rollback strategy"
        ]),
        "questions": source.get("questions", []),
        "decision_options": ["approve", "request_changes", "comment", "defer", "decline"],
        "decision": None,
        "provenance": source.get("provenance", {}),
        "read_only": True,
        "approval_submitted": False,
        "github_review_submitted": False,
        "merge_performed": False,
        "authorization_granted": False
    }
    packet["packet_sha256"] = _digest(packet)
    return packet


def consolidate_ai_reports(source: dict[str, Any]) -> dict[str, Any]:
    repository = _required(source, "repository", "input")
    number = _required(source, "pull_request", "input")
    base_sha = _full_hex(_required(source, "base_sha", "input"), 40, "base_sha")
    head_sha = _full_hex(_required(source, "head_sha", "input"), 40, "head_sha")
    diff_sha = _full_hex(_required(source, "diff_sha256", "input"), 64, "diff_sha256")
    reports = source.get("agent_reports")
    if not isinstance(reports, list) or not reports:
        raise HandoffError("agent_reports must be a non-empty array")
    findings: dict[tuple[str, int | None, str], dict[str, Any]] = {}
    agents, limitations = [], []
    complete = True
    critical = False
    for report in reports:
        if report.get("repository") != repository or report.get("pull_request") != number:
            raise HandoffError("agent report PR identity mismatch")
        if _full_hex(report.get("base_sha"), 40, "agent_report.base_sha") != base_sha or _full_hex(report.get("head_sha"), 40, "agent_report.head_sha") != head_sha:
            raise HandoffError("agent report is stale or bound to a different base/head SHA")
        if _full_hex(report.get("diff_sha256"), 64, "agent_report.diff_sha256") != diff_sha:
            raise HandoffError("agent report diff digest mismatch")
        if report.get("status") not in ("complete", "partial", "failed"):
            raise HandoffError("agent report status must be complete, partial, or failed")
        coverage = report.get("coverage", {})
        if not isinstance(coverage, dict):
            raise HandoffError("agent report coverage must be an object")
        if coverage.get("complete") is not True or report.get("status") != "complete":
            complete = False
        limitations.extend(coverage.get("limitations", []))
        agents.append({
            "role": _required(report, "role", "agent_report"),
            "model_version": _required(report, "model_version", "agent_report"),
            "prompt_version": _required(report, "prompt_version", "agent_report"),
            "status": report.get("status", "failed"),
            "limitations": report.get("limitations", [])
        })
        for finding in report.get("findings", []):
            for field in ("id", "severity", "confidence", "path", "description", "evidence"):
                _required(finding, field, "finding")
            if finding["severity"] not in ("critical", "high", "medium", "low", "informational"):
                raise HandoffError("finding severity is invalid")
            if finding["confidence"] not in ("high", "medium", "low"):
                raise HandoffError("finding confidence is invalid")
            key = (finding["path"], finding.get("line"), finding["description"].strip().casefold())
            if key not in findings:
                findings[key] = {**finding, "agent": report["role"], "agents": [report["role"]], "severity_disagreement": False}
            else:
                prior = findings[key]
                prior["agents"].append(report["role"])
                prior["severity_disagreement"] |= prior["severity"] != finding["severity"]
                if ("critical", "high", "medium", "low", "informational").index(finding["severity"]) < ("critical", "high", "medium", "low", "informational").index(prior["severity"]):
                    prior["severity"] = finding["severity"]
                    prior["confidence"] = finding["confidence"]
            critical |= finding["severity"] == "critical"
    ordered = sorted(findings.values(), key=lambda item: (
        ("critical", "high", "medium", "low", "informational").index(item["severity"]),
        item["path"], item.get("line") or 0, item["id"]))
    if source.get("files_uninspected"):
        complete = False
    verdict = "blocked" if critical else "findings_present" if ordered else "no_findings_within_scope" if complete else "indeterminate"
    if not complete and not critical:
        verdict = "indeterminate"
    report = {
        "schema_version": 1, "repository": repository, "pull_request": number,
        "base_sha": base_sha, "head_sha": head_sha, "diff_sha256": diff_sha,
        "verdict": verdict,
        "coverage": {"complete": complete, "files_inspected": sorted(set(source.get("files_inspected", []))),
                     "files_uninspected": sorted(set(source.get("files_uninspected", []))),
                     "limitations": sorted(set(limitations + source.get("limitations", [])))},
        "findings": ordered, "agents": agents,
        "read_only": True, "approval_granted": False,
        "github_review_submitted": False, "merge_performed": False
    }
    report["report_sha256"] = _digest(report)
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("human-packet", "ai-consolidate"))
    parser.add_argument("--input", required=True, type=Path)
    args = parser.parse_args()
    try:
        source = json.loads(args.input.read_text(encoding="utf-8"))
        result = build_human_packet(source) if args.mode == "human-packet" else consolidate_ai_reports(source)
    except (OSError, json.JSONDecodeError, HandoffError) as exc:
        print(f"handoff error: {exc}", file=sys.stderr)
        return 2
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
