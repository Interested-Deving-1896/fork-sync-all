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


def _object(value: Any, label: str) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise HandoffError(f"{label} must be an object")
    return value


def _strings(value: Any, label: str) -> list[str]:
    if not isinstance(value, list) or any(not isinstance(item, str) for item in value):
        raise HandoffError(f"{label} must be an array of strings")
    return value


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
    source = _object(source, "input")
    verdict = _object(_required(source, "amrve_report", "input"), "amrve_report")
    pr = _object(_required(source, "pull_request", "input"), "pull_request")
    claimed_digest = _full_hex(_required(verdict, "sha256", "amrve_report"), 64, "amrve_report.sha256")
    unsigned_report = dict(verdict)
    unsigned_report.pop("sha256", None)
    if _digest(unsigned_report) != claimed_digest:
        raise HandoffError("AMRVE report digest mismatch; report content is not integrity-bound")
    if verdict.get("read_only") is not True or verdict.get("authorization_granted") is not False:
        raise HandoffError("AMRVE report must explicitly be read-only and non-authorizing")
    if verdict.get("merge_performed") is not False:
        raise HandoffError("AMRVE report must explicitly state that no merge was performed")
    report_prs = verdict.get("pull_requests")
    if not isinstance(report_prs, list) or any(not isinstance(item, dict) for item in report_prs):
        raise HandoffError("AMRVE pull_requests must be an array of objects")
    result = next((item for item in report_prs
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
    if result.get("verdict") not in ("ready_for_merge_review", "not_ready", "blocked", "draft", "indeterminate"):
        raise HandoffError("AMRVE verdict is invalid")
    _strings(result.get("blockers"), "AMRVE.blockers")
    _strings(result.get("missing_evidence"), "AMRVE.missing_evidence")
    if not isinstance(pr.get("repository"), str) or "/" not in pr["repository"]:
        raise HandoffError("pull_request.repository must be owner/name")
    number = pr.get("number")
    if isinstance(number, bool) or not isinstance(number, int) or number < 1:
        raise HandoffError("pull_request.number must be a positive integer")
    files = _strings(pr.get("changed_files"), "pull_request.changed_files")
    evidence = _object(source.get("evidence", {}), "evidence")
    checks = evidence.get("checks", [])
    if not isinstance(checks, list) or any(not isinstance(item, dict) for item in checks):
        raise HandoffError("evidence.checks must be an array of objects")
    reviews = _object(evidence.get("reviews", {}), "evidence.reviews")
    policy = _object(evidence.get("policy", {"status": "unknown"}), "evidence.policy")
    dependencies = evidence.get("dependencies", [])
    if not isinstance(dependencies, list) or any(not isinstance(item, dict) for item in dependencies):
        raise HandoffError("evidence.dependencies must be an array of objects")
    risk_prompts = _strings(source.get("risk_prompts", [
        "Correctness and regression risk", "Security and trust-boundary impact",
        "API/schema compatibility", "Data-loss or migration risk",
        "Reliability and operational impact", "Test coverage and rollback strategy"
    ]), "risk_prompts")
    questions = _strings(source.get("questions", []), "questions")
    provenance = _object(source.get("provenance", {}), "provenance")
    packet = {
        "schema_version": 1,
        "packet_type": "human_merge_review",
        "repository": pr["repository"],
        "pull_request": pr["number"],
        "url": pr.get("url"),
        "base_sha": expected_base,
        "head_sha": expected_head,
        "amrve_assessment_id": verdict.get("assessment_id"),
        "amrve_report_sha256": claimed_digest,
        "amrve_verdict": result["verdict"],
        "blockers": list(result.get("blockers", [])),
        "missing_evidence": list(result.get("missing_evidence", [])),
        "changed_files": sorted(set(files)),
        "checks": checks,
        "reviews": reviews,
        "policy": policy,
        "dependencies": dependencies,
        "risk_prompts": risk_prompts,
        "questions": questions,
        "decision_options": ["approve", "request_changes", "comment", "defer", "decline"],
        "decision": None,
        "provenance": provenance,
        "read_only": True,
        "approval_submitted": False,
        "github_review_submitted": False,
        "merge_performed": False,
        "authorization_granted": False
    }
    packet["packet_sha256"] = _digest(packet)
    return packet


def consolidate_ai_reports(source: dict[str, Any]) -> dict[str, Any]:
    source = _object(source, "input")
    repository = _required(source, "repository", "input")
    number = _required(source, "pull_request", "input")
    if not isinstance(repository, str) or "/" not in repository:
        raise HandoffError("repository must be owner/name")
    if isinstance(number, bool) or not isinstance(number, int) or number < 1:
        raise HandoffError("pull_request must be a positive integer")
    base_sha = _full_hex(_required(source, "base_sha", "input"), 40, "base_sha")
    head_sha = _full_hex(_required(source, "head_sha", "input"), 40, "head_sha")
    diff_sha = _full_hex(_required(source, "diff_sha256", "input"), 64, "diff_sha256")
    reports = source.get("agent_reports")
    if not isinstance(reports, list) or not reports:
        raise HandoffError("agent_reports must be a non-empty array")
    if any(not isinstance(report, dict) for report in reports):
        raise HandoffError("each agent report must be an object")
    inspected_files = _strings(source.get("files_inspected"), "files_inspected")
    uninspected_files = _strings(source.get("files_uninspected", []), "files_uninspected")
    if not inspected_files:
        raise HandoffError("files_inspected must identify at least one reviewed file")
    source_limitations = _strings(source.get("limitations", []), "limitations")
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
        coverage_limitations = _strings(coverage.get("limitations", []), "agent_report.coverage.limitations")
        report_limitations = _strings(report.get("limitations", []), "agent_report.limitations")
        report_findings = report.get("findings")
        if not isinstance(report_findings, list) or any(not isinstance(item, dict) for item in report_findings):
            raise HandoffError("agent_report.findings must be an array of objects")
        if coverage.get("complete") is not True or report.get("status") != "complete":
            complete = False
        limitations.extend(coverage_limitations)
        role = _required(report, "role", "agent_report")
        model_version = _required(report, "model_version", "agent_report")
        prompt_version = _required(report, "prompt_version", "agent_report")
        if not all(isinstance(value, str) for value in (role, model_version, prompt_version)):
            raise HandoffError("agent role, model_version, and prompt_version must be strings")
        agents.append({
            "role": role,
            "model_version": model_version,
            "prompt_version": prompt_version,
            "status": report.get("status", "failed"),
            "limitations": report_limitations
        })
        for finding in report_findings:
            for field in ("id", "severity", "confidence", "path", "description", "evidence"):
                _required(finding, field, "finding")
            if not isinstance(finding["id"], str):
                raise HandoffError("finding id must be a string")
            if finding["severity"] not in ("critical", "high", "medium", "low", "informational"):
                raise HandoffError("finding severity is invalid")
            if finding["confidence"] not in ("high", "medium", "low"):
                raise HandoffError("finding confidence is invalid")
            if not isinstance(finding["path"], str) or not finding["path"]:
                raise HandoffError("finding path must be a non-empty string")
            if not isinstance(finding["description"], str) or not finding["description"].strip():
                raise HandoffError("finding description must be a non-empty string")
            if not isinstance(finding["evidence"], str) or not finding["evidence"].strip():
                raise HandoffError("finding evidence must be a non-empty string")
            line = finding.get("line")
            if line is not None and (isinstance(line, bool) or not isinstance(line, int) or line < 1):
                raise HandoffError("finding line must be a positive integer when supplied")
            if finding["path"] not in inspected_files:
                raise HandoffError(
                    "finding path is outside the declared inspected-file inventory: " + finding["path"]
                )
            if not finding["id"].strip():
                raise HandoffError("finding id must be a non-empty string")
            key = (finding["path"], line, finding["description"].strip().casefold())
            if key not in findings:
                findings[key] = {**finding, "agent": role, "agents": [role], "severity_disagreement": False}
            else:
                prior = findings[key]
                prior["agents"].append(role)
                prior["severity_disagreement"] |= prior["severity"] != finding["severity"]
                if ("critical", "high", "medium", "low", "informational").index(finding["severity"]) < ("critical", "high", "medium", "low", "informational").index(prior["severity"]):
                    prior["severity"] = finding["severity"]
                    prior["confidence"] = finding["confidence"]
            critical |= finding["severity"] == "critical"
    ordered = sorted(findings.values(), key=lambda item: (
        ("critical", "high", "medium", "low", "informational").index(item["severity"]),
        item["path"], item.get("line") or 0, item["id"]))
    if uninspected_files:
        complete = False
    verdict = "blocked" if critical else "findings_present" if ordered else "no_findings_within_scope" if complete else "indeterminate"
    if not complete and not critical:
        verdict = "indeterminate"
    report = {
        "schema_version": 1, "repository": repository, "pull_request": number,
        "base_sha": base_sha, "head_sha": head_sha, "diff_sha256": diff_sha,
        "verdict": verdict,
        "coverage": {"complete": complete, "files_inspected": sorted(set(inspected_files)),
                     "files_uninspected": sorted(set(uninspected_files)),
                     "limitations": sorted(set(limitations + source_limitations))},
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
