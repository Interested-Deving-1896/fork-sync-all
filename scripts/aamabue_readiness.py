#!/usr/bin/env python3
"""Read-only AAMABUE readiness evaluator.

Consumes a normalized, revision-pinned evidence snapshot and emits a deterministic
eligibility report. This module has no provider client, credentials, subprocess
calls, or write/merge capability. A positive result means dry-run eligible only.
"""
from __future__ import annotations

import json
import re
import sys
from typing import Any

VERSION = "0.1.0"
_SHA = re.compile(r"^(?:[0-9a-f]{40}|[0-9a-f]{64})$")
KNOWN_NON_SUCCESS = {
    "pending", "queued", "in_progress", "failure", "failed", "error",
    "cancelled", "timed_out", "action_required", "neutral", "skipped",
    "startup_failure", "stale",
}


def evaluate(snapshot: dict[str, Any]) -> dict[str, Any]:
    """Evaluate a normalized snapshot; never authorize or perform a mutation."""
    blockers: list[str] = []
    unknowns: list[str] = []
    stale: list[str] = []
    evidence: dict[str, Any] = {}

    if not isinstance(snapshot, dict):
        raise ValueError("snapshot must be a JSON object")
    if snapshot.get("schema_version") != "1":
        unknowns.append("unsupported_or_missing_schema_version")

    for field in ("operation_id", "repository", "request_id", "source_ref", "target_ref"):
        if not isinstance(snapshot.get(field), str) or not snapshot[field].strip():
            unknowns.append(f"missing:{field}")

    if snapshot.get("event_type") != "branch_updated":
        blockers.append("not_a_branch_update_event")
    if snapshot.get("update_completed") is not True:
        unknowns.append("branch_update_completion_unverified")

    expected_head = snapshot.get("expected_head_sha")
    observed_head = snapshot.get("observed_head_sha")
    expected_base = snapshot.get("expected_base_sha")
    observed_base = snapshot.get("observed_base_sha")
    for label, value in (
        ("expected_head_sha", expected_head), ("observed_head_sha", observed_head),
        ("expected_base_sha", expected_base), ("observed_base_sha", observed_base),
    ):
        if not isinstance(value, str) or not _SHA.fullmatch(value):
            unknowns.append(f"invalid_or_missing:{label}")
    if all(isinstance(x, str) and _SHA.fullmatch(x) for x in
           (expected_head, observed_head, expected_base, observed_base)):
        if expected_head != observed_head:
            stale.append("head_sha_changed_or_update_not_verified")
        if expected_base != observed_base:
            stale.append("base_sha_changed_or_update_not_verified")
    evidence["head_sha"] = observed_head if isinstance(observed_head, str) else None
    evidence["base_sha"] = observed_base if isinstance(observed_base, str) else None

    if snapshot.get("checks_discovery_complete") is not True:
        unknowns.append("required_checks_discovery_incomplete")
    required_names = snapshot.get("required_check_names")
    checks = snapshot.get("required_checks")
    if not isinstance(required_names, list) or any(
        not isinstance(name, str) or not name.strip() for name in required_names
    ):
        unknowns.append("required_check_names_unknown")
        required_names = []
    elif len(set(required_names)) != len(required_names):
        unknowns.append("required_check_names_duplicated")
    if not isinstance(checks, list):
        unknowns.append("required_checks_evidence_missing")
        checks = []

    by_name: dict[str, list[dict[str, Any]]] = {}
    for item in checks:
        if not isinstance(item, dict) or not isinstance(item.get("name"), str) or not item["name"].strip():
            unknowns.append("malformed_required_check_evidence")
            continue
        by_name.setdefault(item["name"], []).append(item)

    for name in required_names:
        matches = by_name.get(name, [])
        if len(matches) != 1:
            unknowns.append(f"required_check_missing_or_duplicated:{name}")
            continue
        item = matches[0]
        conclusion = item.get("conclusion")
        if not isinstance(conclusion, str):
            unknowns.append(f"required_check_conclusion_unknown:{name}")
        elif conclusion != "success":
            if conclusion in KNOWN_NON_SUCCESS:
                blockers.append(f"required_check_not_success:{name}:{conclusion}")
            else:
                unknowns.append(f"required_check_conclusion_unrecognized:{name}:{conclusion}")
        if item.get("head_sha") != observed_head or item.get("base_sha") != observed_base:
            stale.append(f"required_check_revision_mismatch:{name}")

    if len(by_name) != len(checks):
        unknowns.append("required_check_inventory_inconsistent")
    if set(by_name) != set(required_names):
        unknowns.append("required_check_inventory_does_not_match_required_names")

    known_state_fields = ("protection_state_known", "rulesets_state_known", "mergeability_known")
    satisfied_fields = ("required_reviews_satisfied", "codeowners_satisfied")
    for field in known_state_fields + satisfied_fields + ("mergeable", "is_open", "is_draft"):
        if field not in snapshot or not isinstance(snapshot[field], bool):
            unknowns.append(f"missing_or_invalid:{field}")

    # A false "known" flag means the provider state is unknown, not that policy is satisfied.
    for field in known_state_fields:
        if snapshot.get(field) is False:
            unknowns.append(f"state_not_known:{field}")
    for field in satisfied_fields:
        if snapshot.get(field) is False:
            blockers.append(f"policy_gate_not_satisfied:{field}")
    if snapshot.get("mergeability_known") is True and snapshot.get("mergeable") is False:
        blockers.append("merge_conflict_or_unmergeable")
    if snapshot.get("is_open") is False:
        blockers.append("request_not_open")
    if snapshot.get("is_draft") is True:
        blockers.append("draft_request")

    if stale:
        decision = "stale"
    elif unknowns:
        decision = "unknown"
    elif blockers:
        decision = "blocked"
    else:
        decision = "dry_run_eligible"

    return {
        "schema_version": "1",
        "evaluator_version": VERSION,
        "engine_id": "agnostic-auto-merge-after-branch-update",
        "decision": decision,
        "eligible_for_dry_run": decision == "dry_run_eligible",
        "eligible_for_live_merge": False,
        "dry_run": True,
        "write_capability": False,
        "merge_performed": False,
        "evidence": evidence,
        "blockers": sorted(set(blockers)),
        "unknowns": sorted(set(unknowns)),
        "stale_evidence": sorted(set(stale)),
    }


def main() -> int:
    try:
        payload = json.load(sys.stdin)
        report = evaluate(payload)
    except (json.JSONDecodeError, ValueError, TypeError) as exc:
        print(json.dumps({"error": str(exc), "write_capability": False,
                          "merge_performed": False}), file=sys.stderr)
        return 2
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
