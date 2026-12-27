#!/usr/bin/env python3
"""Offline, deterministic, read-only end-to-end readiness gap evaluator."""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from datetime import datetime
from pathlib import Path
from typing import Any

STATES = {"passed", "partial", "missing", "blocked", "failed", "stale", "inaccessible", "unsupported", "not_applicable", "unknown"}
DIMS = {"design", "implementation", "contracts", "tests", "integration", "dependencies", "registry", "workflow_bindings", "authorization_enforcement", "provider_capability", "execution", "independent_verification", "documentation_operator_controls", "recovery", "operational_acceptance", "operational_observation"}
SEVERITIES = {"critical", "high", "medium", "low", "info"}
FOUNDATION = {"design", "implementation", "contracts", "tests"}
INTEGRATION = FOUNDATION | {"integration", "dependencies", "registry"}
EXECUTION = INTEGRATION | {"workflow_bindings", "authorization_enforcement", "provider_capability"}


class AssessmentError(ValueError):
    """Invalid assessment snapshot."""


def nonempty(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


def parse_timestamp(value: Any, field: str) -> datetime:
    if not nonempty(value):
        raise AssessmentError(f"{field} must be an ISO-8601 timestamp")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise AssessmentError(f"{field} must be an ISO-8601 timestamp") from exc
    if parsed.tzinfo is None:
        raise AssessmentError(f"{field} must include a timezone")
    return parsed


def evidence_record_qualifies(evidence: Any, allowed_revisions: set[str], assessed_at: datetime) -> bool:
    if not isinstance(evidence, dict):
        return False
    if not all(nonempty(evidence.get(key)) for key in ("reference", "source_revision", "observed_at")):
        return False
    if evidence.get("source_revision") not in allowed_revisions:
        return False
    if evidence.get("verified") is not True or evidence.get("exact_scope") is not True or evidence.get("fresh") is not True:
        return False
    try:
        return parse_timestamp(evidence["observed_at"], "evidence.observed_at") <= assessed_at
    except AssessmentError:
        return False


def evidence_is_qualifying(items: Any, allowed_revisions: set[str], assessed_at: datetime) -> bool:
    return isinstance(items, list) and any(
        evidence_record_qualifies(evidence, allowed_revisions, assessed_at) for evidence in items
    )


def evidence_freshness(items: list[Any], allowed_revisions: set[str], assessed_at: datetime) -> str:
    if not items:
        return "no_evidence"
    for evidence in items:
        if not isinstance(evidence, dict):
            continue
        try:
            evidence_at = parse_timestamp(evidence.get("observed_at"), "evidence.observed_at")
        except AssessmentError:
            continue
        if (evidence.get("source_revision") in allowed_revisions
                and evidence.get("verified") is True
                and evidence.get("exact_scope") is True
                and evidence.get("fresh") is True
                and evidence_at <= assessed_at):
            return "fresh"
    if any(isinstance(e, dict) and e.get("fresh") is False for e in items):
        return "stale"
    return "unqualified"


def find_cycles(requirements: dict[str, dict[str, Any]]) -> set[str]:
    visiting, visited, stack, cycles = set(), set(), [], set()

    def visit(node: str) -> None:
        if node in visiting:
            if node in stack:
                cycles.update(stack[stack.index(node):])
            return
        if node in visited:
            return
        visiting.add(node)
        stack.append(node)
        for dependency in requirements[node].get("dependencies", []):
            visit(dependency)
        stack.pop()
        visiting.remove(node)
        visited.add(node)

    for key in sorted(requirements):
        visit(key)
    return cycles


def canonical_digest(value: dict[str, Any]) -> str:
    canonical = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def assess(data: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(data, dict) or type(data.get("schema_version")) is not int or data["schema_version"] != 1:
        raise AssessmentError("schema_version must be integer 1")
    for key in ("assessment_id", "evaluator_version"):
        if not nonempty(data.get(key)):
            raise AssessmentError(f"{key} is required")
    assessed_at = parse_timestamp(data.get("observed_at"), "observed_at")

    scope = data.get("scope")
    if not isinstance(scope, dict) or not nonempty(scope.get("type")) or not nonempty(scope.get("id")):
        raise AssessmentError("scope.type and scope.id are required")
    revisions = scope.get("source_revisions")
    if not isinstance(revisions, dict) or not revisions or any(not nonempty(k) or not nonempty(v) for k, v in revisions.items()):
        raise AssessmentError("scope.source_revisions must contain exact source revisions")
    allowed_revisions = set(revisions.values())

    criteria = data.get("acceptance_criteria")
    if not isinstance(criteria, list) or not criteria or any(not nonempty(item) for item in criteria):
        raise AssessmentError("acceptance_criteria must be a non-empty string array")
    coverage = data.get("coverage")
    if not isinstance(coverage, dict) or type(coverage.get("complete")) is not bool:
        raise AssessmentError("coverage.complete boolean is required")
    for key in ("inspected_sources", "uninspected_sources", "limitations"):
        if not isinstance(coverage.get(key), list) or any(not nonempty(item) for item in coverage[key]):
            raise AssessmentError(f"coverage.{key} must be a string array")
    if coverage["complete"] and coverage["uninspected_sources"]:
        raise AssessmentError("coverage cannot be complete while uninspected_sources is non-empty")
    if coverage["complete"] and not coverage["inspected_sources"]:
        raise AssessmentError("coverage cannot be complete without inspected_sources")

    raw = data.get("requirements")
    if not isinstance(raw, list) or not raw:
        raise AssessmentError("requirements must be a non-empty array")
    requirements: dict[str, dict[str, Any]] = {}
    for item in raw:
        if not isinstance(item, dict) or not nonempty(item.get("id")):
            raise AssessmentError("requirement id is required")
        rid = item["id"]
        if rid in requirements:
            raise AssessmentError(f"duplicate requirement id: {rid}")
        if item.get("dimension") not in DIMS:
            raise AssessmentError(f"unknown dimension for {rid}")
        if not nonempty(item.get("owner")):
            raise AssessmentError(f"authoritative owner required for {rid}")
        if type(item.get("mandatory")) is not bool or item.get("state") not in STATES:
            raise AssessmentError(f"invalid mandatory/state for {rid}")
        if item.get("severity") not in SEVERITIES:
            raise AssessmentError(f"valid severity required for {rid}")
        for key in ("impact", "next_verification_source"):
            if not nonempty(item.get(key)):
                raise AssessmentError(f"{key} is required for {rid}")
        dependencies = item.get("dependencies", [])
        if not isinstance(dependencies, list) or any(not nonempty(dep) for dep in dependencies):
            raise AssessmentError(f"invalid dependencies for {rid}")
        closure = item.get("closure_criteria")
        if not isinstance(closure, list) or not closure or any(not nonempty(value) for value in closure):
            raise AssessmentError(f"closure criteria required for {rid}")
        evidence = item.get("evidence", [])
        if not isinstance(evidence, list):
            raise AssessmentError(f"evidence must be an array for {rid}")
        rationale = item.get("rationale", [])
        if not (nonempty(rationale) or isinstance(rationale, list) and all(nonempty(value) for value in rationale)):
            if rationale not in (None, []):
                raise AssessmentError(f"rationale must be a string or string array for {rid}")
        requirements[rid] = dict(item)

    for rid, item in requirements.items():
        for dependency in item.get("dependencies", []):
            if dependency not in requirements:
                raise AssessmentError(f"unknown dependency {dependency} on {rid}")

    cycles = find_cycles(requirements)
    evaluated: dict[str, dict[str, Any]] = {}
    for rid, item in requirements.items():
        state = item["state"]
        raw_rationale = item.get("rationale", [])
        reasons = [raw_rationale] if nonempty(raw_rationale) else list(raw_rationale or [])
        if rid in cycles:
            state = "blocked"
            reasons.append("dependency cycle detected")
        elif state == "passed" and not evidence_is_qualifying(item.get("evidence"), allowed_revisions, assessed_at):
            state = "unknown"
            reasons.append("claimed pass lacks fresh, verified, exact-scope evidence on a pinned revision at or before assessment time")
        elif state == "not_applicable" and not (
            (nonempty(raw_rationale) or isinstance(raw_rationale, list) and any(nonempty(value) for value in raw_rationale))
            and item.get("owner_confirmed_not_applicable") is True
        ):
            state = "unknown"
            reasons.append("not_applicable requires rationale and owner confirmation")
        evidence = item.get("evidence", [])
        evaluated[rid] = {
            "id": rid,
            "dimension": item["dimension"],
            "owner": item["owner"],
            "mandatory": item["mandatory"],
            "state": state,
            "severity": item["severity"],
            "impact": item["impact"],
            "dependencies": sorted(item.get("dependencies", [])),
            "closure_criteria": item["closure_criteria"],
            "next_authoritative_verification_source": item["next_verification_source"],
            "evidence": evidence,
            "evidence_freshness": evidence_freshness(evidence, allowed_revisions, assessed_at),
            "rationale": sorted(set(value for value in reasons if nonempty(value))),
        }

    changed = True
    while changed:
        changed = False
        for item in evaluated.values():
            if item["state"] == "passed":
                unresolved = [dep for dep in item["dependencies"] if evaluated[dep]["state"] not in ("passed", "not_applicable")]
                if unresolved:
                    item["state"] = "blocked"
                    item["rationale"].append("unresolved prerequisites: " + ", ".join(unresolved))
                    changed = True

    mandatory = [item for item in evaluated.values() if item["mandatory"]]
    dimension_states: dict[str, str] = {}
    for dimension in sorted(DIMS):
        group = [item for item in mandatory if item["dimension"] == dimension]
        if not group:
            dimension_states[dimension] = "not_assessed"
        elif all(item["state"] in ("passed", "not_applicable") for item in group):
            dimension_states[dimension] = "passed"
        elif any(item["state"] in ("blocked", "failed", "unsupported") for item in group):
            dimension_states[dimension] = "blocked"
        elif any(item["state"] in ("unknown", "stale", "inaccessible") for item in group):
            dimension_states[dimension] = "evidence_incomplete"
        else:
            dimension_states[dimension] = "incomplete"

    states = {item["state"] for item in mandatory}
    if not mandatory:
        readiness = "not_assessed"
    elif states & {"blocked", "failed", "unsupported"}:
        readiness = "blocked"
    elif not coverage["complete"] or coverage["uninspected_sources"]:
        readiness = "evidence_incomplete"
    elif states & {"unknown", "stale", "inaccessible"}:
        readiness = "evidence_incomplete"
    elif states & {"missing", "partial"}:
        readiness = "incomplete"
    elif not FOUNDATION.issubset({dim for dim, state in dimension_states.items() if state == "passed"}):
        readiness = "incomplete"
    elif not INTEGRATION.issubset({dim for dim, state in dimension_states.items() if state == "passed"}):
        readiness = "implementation_ready"
    elif not EXECUTION.issubset({dim for dim, state in dimension_states.items() if state == "passed"}):
        readiness = "integration_ready"
    else:
        # Operational observation upgrades verified completion to sustained operation;
        # its absence or staleness must not erase otherwise-proven end-to-end execution.
        completion_requirements = [
            item for item in mandatory if item["dimension"] != "operational_observation"
        ]
        all_done = all(item["state"] in ("passed", "not_applicable") for item in completion_requirements)
        independent = any(
            item["dimension"] == "independent_verification" and item["state"] == "passed" and any(
                evidence_record_qualifies(e, allowed_revisions, assessed_at) and e.get("independent") is True
                for e in item["evidence"]
            ) for item in mandatory
        )
        execution_proven = any(item["dimension"] == "execution" and item["state"] == "passed" for item in mandatory)
        if all_done and independent and execution_proven:
            sustained = any(
                item["dimension"] == "operational_observation" and item["state"] == "passed" and any(
                    evidence_record_qualifies(e, allowed_revisions, assessed_at)
                    and nonempty(e.get("observation_window"))
                    for e in item["evidence"]
                ) for item in mandatory
            )
            readiness = "operationally_sustained" if sustained else "verified_end_to_end"
        else:
            readiness = "execution_ready"

    gaps = []
    for item in sorted(evaluated.values(), key=lambda value: value["id"]):
        if item["mandatory"] and item["state"] not in ("passed", "not_applicable"):
            gaps.append({
                "gap_id": "gap:" + item["id"],
                "requirement_id": item["id"],
                "dimension": item["dimension"],
                "state": item["state"],
                "severity": item["severity"],
                "impact": item["impact"],
                "owner": item["owner"],
                "dependencies": item["dependencies"],
                "closure_criteria": item["closure_criteria"],
                "next_authoritative_verification_source": item["next_authoritative_verification_source"],
                "evidence_freshness": item["evidence_freshness"],
                "evidence": item["evidence"],
                "rationale": item["rationale"],
            })

    report = {
        "schema_version": 1,
        "engine": "end-to-end-readiness",
        "assessment_id": data["assessment_id"],
        "scope": scope,
        "observed_at": data["observed_at"],
        "evaluator_version": data["evaluator_version"],
        "readiness": readiness,
        "dimension_states": dimension_states,
        "coverage": coverage,
        "acceptance_criteria": criteria,
        "requirements": [evaluated[key] for key in sorted(evaluated)],
        "gaps": gaps,
        "summary": {
            "mandatory": len(mandatory),
            "passed": sum(item["state"] in ("passed", "not_applicable") for item in mandatory),
            "open_gaps": len(gaps),
            "dependency_cycles": sorted(cycles),
        },
        "read_only": True,
        "authorization_granted": False,
        "writes_performed": False,
        "execution_performed": False,
        "limitations": sorted(set(coverage["limitations"] + [
            "Assessment is limited to supplied snapshots and declared source coverage.",
            "Evidence freshness is source-attested; this evaluator does not independently collect provider state.",
            "This evaluator does not authorize actions or execute remediation.",
        ])),
    }
    report["report_sha256"] = canonical_digest(report)
    return report


def render_markdown(report: dict[str, Any]) -> str:
    lines = [
        "# End-to-end readiness assessment", "",
        f"- Scope: {report['scope']['type']} / {report['scope']['id']}",
        f"- Readiness: **{report['readiness']}**",
        f"- Assessment: {report['assessment_id']}",
        f"- Observed: {report['observed_at']}",
        f"- Coverage complete: {report['coverage']['complete']}",
        f"- Mandatory requirements passed: {report['summary']['passed']}/{report['summary']['mandatory']}",
        f"- Open mandatory gaps: {report['summary']['open_gaps']}",
        f"- Report SHA-256: `{report['report_sha256']}`", "",
        "## Remaining gaps", "",
        "| Requirement | Dimension | State | Severity | Owner | Next verifier |",
        "|---|---|---|---|---|---|",
    ]
    for gap in report["gaps"]:
        lines.append(f"| {gap['requirement_id']} | {gap['dimension']} | {gap['state']} | {gap['severity']} | {gap['owner']} | {gap['next_authoritative_verification_source']} |")
    if not report["gaps"]:
        lines.append("| — | — | — | — | — | No mandatory gaps in supplied evidence. |")
    lines += ["", "## Safety boundary", "",
        "Read-only assessment. No authorization was granted, no execution was performed, and no writes were made.", "",
        "## Limitations", ""]
    lines.extend("- " + value for value in report["limitations"])
    return "\n".join(lines) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", required=True)
    parser.add_argument("--format", choices=("json", "markdown"), default="json")
    args = parser.parse_args()
    try:
        report = assess(json.loads(Path(args.input).read_text(encoding="utf-8")))
    except (OSError, json.JSONDecodeError, AssessmentError) as exc:
        print(f"end-to-end-readiness: {exc}", file=sys.stderr)
        return 2
    output = json.dumps(report, indent=2, sort_keys=True) if args.format == "json" else render_markdown(report)
    print(output, end="\n" if args.format == "json" else "")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
