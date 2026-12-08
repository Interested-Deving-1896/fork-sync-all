#!/usr/bin/env python3
"""Deterministic, offline readiness evaluator for the FSA Full Pipeline.

This module evaluates an already-normalized evidence bundle. It does not
collect evidence, contact providers, execute repository content, dispatch
workflows, read credentials, or authorize mutations.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

TIERS = (
    "audit_only",
    "offline_simulation_ready",
    "plan_ready",
    "rehearsal_ready",
    "live_candidate",
)
REQUIRED_CHECKS = {
    "audit_only": (
        "source_revision_pinned", "graph_inventory_complete",
        "contract_inventory_complete", "binding_inventory_complete",
        "dispatch_inventory_complete", "writer_inventory_complete",
        "dynamic_routes_resolved", "evidence_fresh",
    ),
    "offline_simulation_ready": (
        "offline_dag_tests_passed", "negative_safety_tests_passed",
    ),
    "plan_ready": (
        "plan_no_child_dispatch", "plan_zero_mutations",
        "mode_propagation_verified",
    ),
    "rehearsal_ready": (
        "all_dispatch_routes_authorized", "all_writer_routes_authorized",
        "rehearsal_inputs_fail_closed", "rehearsal_zero_mutations_proven",
        "mirror_deferral_enforced", "queue_inventory_complete",
        "quota_capacity_verified", "lease_serialized",
        "protected_resources_reviewed",
    ),
    "live_candidate": (
        "explicit_live_scope_present", "live_writer_authorization_enforced",
        "mirror_policy_allows_live", "live_preconditions_verified",
        "independent_postconditions_defined", "cleanup_recovery_defined",
        "capacity_reservation_verified",
    ),
}
COVERAGE_PAIRS = (
    ("stages", "expected_stages", "observed_stages"),
    ("child_workflows", "expected_child_workflows", "observed_child_workflows"),
    ("stage_contracts", "expected_contracts", "observed_contracts"),
    ("workflow_bindings", "expected_bindings", "observed_bindings"),
    ("dispatch_routes", "expected_dispatch_routes", "observed_dispatch_routes"),
    ("writer_routes", "expected_writer_routes", "observed_writer_routes"),
)
SHA256 = re.compile(r"^(?:[0-9a-f]{40}|[0-9a-f]{64})$")
DIGEST_SHA256 = re.compile(r"^[0-9a-f]{64}$")


class AuditError(ValueError):
    pass


def _unique_json_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise AuditError(f"duplicate JSON key: {key}")
        result[key] = value
    return result


def _timestamp(value: Any, field: str) -> datetime:
    if not isinstance(value, str):
        raise AuditError(f"{field} must be an ISO-8601 string")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise AuditError(f"{field} is not a valid ISO-8601 timestamp") from exc
    if parsed.tzinfo is None:
        raise AuditError(f"{field} must include a timezone")
    return parsed.astimezone(timezone.utc)


def _string_list(value: Any, field: str) -> list[str]:
    if not isinstance(value, list) or any(not isinstance(x, str) or not x for x in value):
        raise AuditError(f"{field} must be an array of non-empty strings")
    if len(value) != len(set(value)):
        raise AuditError(f"{field} contains duplicate entries")
    return value


def _coverage_findings(coverage: dict[str, Any]) -> list[str]:
    findings: list[str] = []
    for name, expected_key, observed_key in COVERAGE_PAIRS:
        expected = set(_string_list(coverage.get(expected_key), expected_key))
        observed = set(_string_list(coverage.get(observed_key), observed_key))
        if not expected:
            findings.append(f"{name}: expected inventory is empty")
        missing = sorted(expected - observed)
        unexpected = sorted(observed - expected)
        if missing:
            findings.append(f"{name}: missing observed entries: {', '.join(missing)}")
        if unexpected:
            findings.append(f"{name}: unexpected observed entries: {', '.join(unexpected)}")
    unresolved = _string_list(coverage.get("unresolved_dynamic_routes", []),
                              "unresolved_dynamic_routes")
    if unresolved:
        findings.append("unresolved dynamic routes: " + ", ".join(unresolved))
    return findings


def evaluate(bundle: dict[str, Any]) -> dict[str, Any]:
    if bundle.get("schema_version") != "1.0":
        raise AuditError("schema_version must be 1.0")
    repository = bundle.get("repository")
    if not isinstance(repository, dict) or not repository.get("full_name"):
        raise AuditError("repository.full_name is required")
    revision = repository.get("revision")
    if not isinstance(revision, str) or not SHA256.fullmatch(revision):
        raise AuditError("repository.revision must be a full 40- or 64-character commit SHA")
    # Git SHA-1 and SHA-256 repositories are both accepted.
    if len(revision) not in (40, 64):
        raise AuditError("repository.revision must be a full commit SHA")
    evaluated_at = _timestamp(bundle.get("evaluated_at"), "evaluated_at")

    evidence_items = bundle.get("evidence")
    if not isinstance(evidence_items, list):
        raise AuditError("evidence must be an array")
    evidence: dict[str, dict[str, Any]] = {}
    evidence_findings: list[str] = []
    for item in evidence_items:
        if not isinstance(item, dict) or not isinstance(item.get("id"), str):
            raise AuditError("each evidence item requires a string id")
        eid = item["id"]
        if eid in evidence:
            raise AuditError(f"duplicate evidence id: {eid}")
        evidence[eid] = item
        if item.get("admission") != "admitted":
            evidence_findings.append(f"{eid}: evidence is not admitted")
        if item.get("revision") != revision:
            evidence_findings.append(f"{eid}: revision does not match audited source")
        if not isinstance(item.get("source"), str) or not item["source"]:
            evidence_findings.append(f"{eid}: source provenance is missing")
        if not isinstance(item.get("digest"), str) or not DIGEST_SHA256.fullmatch(item["digest"]):
            evidence_findings.append(f"{eid}: valid SHA-256 digest is missing")
        if item.get("coverage_complete") is not True:
            evidence_findings.append(f"{eid}: evidence coverage is incomplete")
        try:
            observed_at = _timestamp(item.get("observed_at"), f"evidence[{eid}].observed_at")
            age_limit = item.get("max_age_seconds")
            if isinstance(age_limit, bool) or not isinstance(age_limit, int) or age_limit <= 0:
                raise AuditError(f"evidence[{eid}].max_age_seconds must be positive")
            age = (evaluated_at - observed_at).total_seconds()
            if age < 0:
                evidence_findings.append(f"{eid}: evidence timestamp is in the future")
            elif age > age_limit:
                evidence_findings.append(f"{eid}: evidence is stale")
        except AuditError as exc:
            evidence_findings.append(str(exc))

    coverage = bundle.get("coverage")
    if not isinstance(coverage, dict):
        raise AuditError("coverage object is required")
    coverage_findings = _coverage_findings(coverage)

    raw_checks = bundle.get("checks")
    if not isinstance(raw_checks, list):
        raise AuditError("checks must be an array")
    checks: dict[str, dict[str, Any]] = {}
    check_findings: dict[str, list[str]] = {}
    for item in raw_checks:
        if not isinstance(item, dict) or not isinstance(item.get("id"), str):
            raise AuditError("each check requires a string id")
        cid = item["id"]
        if cid in checks:
            raise AuditError(f"duplicate check id: {cid}")
        checks[cid] = item
        reasons: list[str] = []
        if item.get("status") != "passed":
            reasons.append(f"status is {item.get('status', 'missing')}, not passed")
        refs = _string_list(item.get("evidence_refs"), f"checks[{cid}].evidence_refs")
        if not refs:
            reasons.append("no evidence references supplied")
        for ref in refs:
            if ref not in evidence:
                reasons.append(f"evidence reference {ref} is missing")
            elif any(f.startswith(ref + ":") for f in evidence_findings):
                reasons.append(f"evidence reference {ref} is not admissible/fresh")
        check_findings[cid] = reasons

    tier_results = []
    highest: str | None = None
    blocked = False
    for tier in TIERS:
        required = REQUIRED_CHECKS[tier]
        blockers: list[str] = []
        if tier == "audit_only":
            blockers.extend(coverage_findings)
            blockers.extend(evidence_findings)
        for cid in required:
            if cid not in checks:
                blockers.append(f"required check missing: {cid}")
            else:
                blockers.extend(f"{cid}: {reason}" for reason in check_findings[cid])
        if blocked:
            blockers.insert(0, "a prerequisite tier is blocked")
        ready = not blockers
        tier_results.append({"tier": tier, "ready": ready, "blockers": blockers})
        if ready and not blocked:
            highest = tier
        else:
            blocked = True

    return {
        "schema_version": "1.0",
        "engine": "agnostic-progress-audit",
        "repository": {"full_name": repository["full_name"], "revision": revision},
        "evaluated_at": evaluated_at.isoformat().replace("+00:00", "Z"),
        "highest_eligible_tier": highest,
        "tiers": tier_results,
        "coverage_findings": coverage_findings,
        "evidence_findings": evidence_findings,
        "check_findings": {k: v for k, v in sorted(check_findings.items()) if v},
        "authority": {
            "dispatch_performed": False,
            "provider_mutations_performed": False,
            "authorization_granted": False,
            "live_run_permitted": False,
        },
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", nargs="?", help="JSON evidence bundle (default: stdin)")
    parser.add_argument("--output", help="write report to this path (default: stdout)")
    args = parser.parse_args()
    try:
        raw = Path(args.input).read_text(encoding="utf-8") if args.input else sys.stdin.read()
        bundle = json.loads(raw, object_pairs_hook=_unique_json_object)
        if not isinstance(bundle, dict):
            raise AuditError("top-level JSON value must be an object")
        report = evaluate(bundle)
        rendered = json.dumps(report, indent=2, sort_keys=True) + "\n"
        if args.output:
            Path(args.output).write_text(rendered, encoding="utf-8")
        else:
            sys.stdout.write(rendered)
        return 0
    except (OSError, json.JSONDecodeError, AuditError) as exc:
        sys.stderr.write(f"progress-audit: {exc}\n")
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
