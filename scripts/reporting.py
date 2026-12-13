#!/usr/bin/env python3
"""Render deterministic, read-only FSA reports from captured evidence JSON."""
from __future__ import annotations
import argparse
import datetime as dt
import json
from pathlib import Path
import re
import sys
from typing import Any

VERSION = "1.0"
SHA_RE = re.compile(r"^[0-9a-fA-F]{40,64}$")
EVIDENCE_STATES = {"observed", "verified", "inconclusive", "stale", "inaccessible", "conflicting", "unsupported"}

class ReportError(ValueError):
    pass

def _nonempty(value: Any, field: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ReportError(f"{field} must be a non-empty string")
    return value.strip()

def _date(value: Any, field: str) -> str:
    value = _nonempty(value, field)
    try:
        parsed = dt.datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ReportError(f"{field} must be an ISO-8601 date-time") from exc
    if parsed.tzinfo is None:
        raise ReportError(f"{field} must include a timezone")
    return parsed.isoformat().replace("+00:00", "Z")

def normalize(source: Any) -> dict[str, Any]:
    if not isinstance(source, dict):
        raise ReportError("input must be a JSON object")
    report_type = source.get("report_type", "general")
    if report_type not in {"general", "committed", "merged"}:
        raise ReportError("report_type must be general, committed, or merged")
    producer, scope, evidence = source.get("producer"), source.get("scope"), source.get("evidence")
    if not isinstance(producer, dict) or not isinstance(scope, dict):
        raise ReportError("producer and scope must be objects")
    if not isinstance(evidence, list):
        raise ReportError("evidence must be an array")
    normalized_evidence, seen = [], set()
    for index, item in enumerate(evidence):
        if not isinstance(item, dict):
            raise ReportError(f"evidence[{index}] must be an object")
        evidence_id = _nonempty(item.get("id"), f"evidence[{index}].id")
        if evidence_id in seen:
            raise ReportError(f"duplicate evidence id: {evidence_id}")
        seen.add(evidence_id)
        state = item.get("state")
        if state not in EVIDENCE_STATES:
            raise ReportError(f"evidence[{index}].state is unsupported")
        observed_at = item.get("observed_at")
        normalized_evidence.append({
            "id": evidence_id,
            "kind": _nonempty(item.get("kind"), f"evidence[{index}].kind"),
            "state": state,
            "source_ref": _nonempty(item.get("source_ref"), f"evidence[{index}].source_ref"),
            "observed_at": _date(observed_at, f"evidence[{index}].observed_at") if observed_at is not None else None,
            "summary": item.get("summary") if isinstance(item.get("summary"), str) else None,
        })
    normalized_evidence.sort(key=lambda item: item["id"])
    normalized = {
        "schema_version": "1.0",
        "report_id": _nonempty(source.get("report_id"), "report_id"),
        "report_type": report_type,
        "generated_at": _date(source.get("generated_at"), "generated_at"),
        "producer": {"id": _nonempty(producer.get("id"), "producer.id"), "version": _nonempty(producer.get("version"), "producer.version")},
        "scope": {
            "repository": _nonempty(scope.get("repository"), "scope.repository"),
            "revision": scope.get("revision") if isinstance(scope.get("revision"), str) else None,
            "operation_id": scope.get("operation_id") if isinstance(scope.get("operation_id"), str) else None,
            "run_id": scope.get("run_id") if isinstance(scope.get("run_id"), str) else None,
        },
        "evidence": normalized_evidence,
        "result": {
            "state": "evidenced" if normalized_evidence and all(x["state"] in {"observed", "verified"} for x in normalized_evidence) else "inconclusive",
            "claims": sorted(set(x.strip() for x in source.get("claims", []) if isinstance(x, str) and x.strip())),
        },
        "limitations": sorted(set(x.strip() for x in source.get("limitations", []) if isinstance(x, str) and x.strip())),
    }
    if report_type == "committed":
        commit = source.get("commit")
        if not isinstance(commit, dict):
            raise ReportError("committed reports require a commit object")
        sha, verification = _nonempty(commit.get("sha"), "commit.sha"), commit.get("verification_state")
        if not SHA_RE.fullmatch(sha):
            raise ReportError("commit.sha must be a full hexadecimal Git object id")
        if verification not in {"verified", "inconclusive"}:
            raise ReportError("commit.verification_state must be verified or inconclusive")
        if verification == "verified" and not any(x["state"] == "verified" for x in normalized_evidence):
            raise ReportError("verified commit requires at least one verified evidence item")
        normalized["commit"] = {"sha": sha.lower(), "ref": _nonempty(commit.get("ref"), "commit.ref"), "verification_state": verification}
    if report_type == "merged":
        merge = source.get("merge")
        if not isinstance(merge, dict):
            raise ReportError("merged reports require a merge object")
        verification, method = merge.get("verification_state"), merge.get("merge_method", "unknown")
        if verification not in {"verified", "inconclusive"}:
            raise ReportError("merge.verification_state must be verified or inconclusive")
        if method not in {"merge", "squash", "rebase", "unknown"}:
            raise ReportError("merge.merge_method is invalid")
        merge_sha = merge.get("merge_sha")
        if merge_sha is not None and (not isinstance(merge_sha, str) or not SHA_RE.fullmatch(merge_sha)):
            raise ReportError("merge.merge_sha must be a full hexadecimal Git object id or null")
        if verification == "verified" and not any(x["state"] == "verified" for x in normalized_evidence):
            raise ReportError("verified merge requires at least one verified evidence item")
        normalized["merge"] = {
            "change_id": _nonempty(merge.get("change_id"), "merge.change_id"),
            "target_ref": _nonempty(merge.get("target_ref"), "merge.target_ref"),
            "merge_method": method,
            "merge_sha": merge_sha.lower() if isinstance(merge_sha, str) else None,
            "verification_state": verification,
        }
    return normalized

def render_markdown(report: dict[str, Any]) -> str:
    lines = [
        f"# FSA {report['report_type'].title()} Report", "",
        f"- Report: {report['report_id']}",
        f"- Schema: {report['schema_version']}",
        f"- Generated: {report['generated_at']}",
        f"- Producer: {report['producer']['id']}@{report['producer']['version']}",
        f"- Repository: {report['scope']['repository']}",
        f"- Result: **{report['result']['state']}**", "", "## Evidence", "",
    ]
    if not report["evidence"]:
        lines.append("No evidence supplied; result is inconclusive.")
    for item in report["evidence"]:
        lines.append(f"- {item['id']} ({item['kind']}): **{item['state']}** — {item['source_ref']}")
        if item["summary"]:
            lines.append(f"  - {item['summary']}")
    if report["limitations"]:
        lines.extend(["", "## Limitations", ""])
        lines.extend(f"- {item}" for item in report["limitations"])
    lines.extend(["", "## Claims", ""])
    lines.extend(f"- {claim}" for claim in report["result"]["claims"])
    return "\n".join(lines) + "\n"

def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path, help="Captured report input JSON")
    parser.add_argument("--format", choices=("json", "markdown"), default="json")
    parser.add_argument("--output", type=Path, help="Output path; stdout when omitted")
    args = parser.parse_args()
    try:
        source = json.loads(args.input.read_text(encoding="utf-8"))
        report = normalize(source)
        rendered = json.dumps(report, indent=2, sort_keys=True) + "\n" if args.format == "json" else render_markdown(report)
        if args.output:
            args.output.write_text(rendered, encoding="utf-8")
        else:
            sys.stdout.write(rendered)
    except (OSError, json.JSONDecodeError, ReportError) as exc:
        print(f"fsa-reporting: {exc}", file=sys.stderr)
        return 2
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
