#!/usr/bin/env python3
"""Deterministic, provider-neutral, read-only PR/MR, branch and head gate evaluator.

Consumes a caller-collected JSON evidence snapshot. It performs no network calls,
provider API access, workflow dispatches, comments, approvals, or repository writes.
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


PROVIDERS = {"github", "gitlab"}
CHECK_STATES = {"success", "failure", "cancelled", "skipped", "neutral", "pending", "missing", "stale", "unknown"}


class GateInputError(ValueError):
    """Raised when the evidence document is structurally invalid."""


def _nonempty(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _sha(value: Any) -> bool:
    return _nonempty(value) and len(value) in (40, 64) and all(c in "0123456789abcdefABCDEF" for c in value)


def _status(status: str, reasons: list[str]) -> dict[str, Any]:
    return {"status": status, "reasons": sorted(set(reasons))}


def _parse_timestamp(value: Any) -> datetime | None:
    if not _nonempty(value):
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        return None
    return parsed.astimezone(timezone.utc)


def _freshness(observed_at: Any, evaluation_time: Any, max_age_seconds: Any) -> str:
    if not isinstance(max_age_seconds, int) or isinstance(max_age_seconds, bool) or max_age_seconds < 0:
        return "unknown"
    observed = _parse_timestamp(observed_at)
    evaluated = _parse_timestamp(evaluation_time)
    if observed is None or evaluated is None:
        return "unknown"
    age_seconds = (evaluated - observed).total_seconds()
    if age_seconds < 0:
        return "unknown"
    return "stale" if age_seconds > max_age_seconds else "fresh"


def evaluate_capacity(data: Any, evaluation_time: Any, max_age_seconds: Any) -> dict[str, Any]:
    if not isinstance(data, dict):
        return _status("unknown", ["capacity evidence is missing or malformed"])
    reasons: list[str] = []
    freshness = _freshness(data.get("observed_at"), evaluation_time, max_age_seconds)
    if freshness == "stale":
        reasons.append("capacity observation is stale")
    elif freshness == "unknown":
        reasons.append("capacity observation freshness is unknown")
    for field in ("api_available", "runner_available", "queue_healthy"):
        if not isinstance(data.get(field), bool):
            reasons.append(f"{field} evidence is missing or invalid")
    minimum = data.get("minimum_quota")
    remaining = data.get("quota_remaining")
    if not isinstance(minimum, int) or isinstance(minimum, bool) or minimum < 0:
        reasons.append("minimum quota policy is missing or invalid")
    if not isinstance(remaining, int) or isinstance(remaining, bool) or remaining < 0:
        reasons.append("API quota evidence is missing or invalid")
    if data.get("api_available") is False or data.get("runner_available") is False:
        reasons.append("API or runner capacity is unavailable")
        return _status("unavailable", reasons)
    if data.get("queue_healthy") is False:
        reasons.append("runner queue is constrained")
    if isinstance(minimum, int) and not isinstance(minimum, bool) and isinstance(remaining, int) and not isinstance(remaining, bool) and remaining >= 0 and remaining < minimum:
        reasons.append("API quota is below the configured minimum")
    if reasons:
        if freshness == "stale":
            return _status("stale", reasons)
        if freshness == "unknown" or any("missing or invalid" in r for r in reasons):
            return _status("unknown", reasons)
        if any("below" in r or "constrained" in r for r in reasons):
            return _status("constrained", reasons)
        return _status("unknown", reasons)
    return _status("ready", [])


def evaluate_request(request: Any, policy: Any) -> dict[str, Any]:
    if not isinstance(request, dict) or not isinstance(policy, dict):
        return _status("unknown", ["request or policy evidence is missing"])
    reasons: list[str] = []
    provider = request.get("provider")
    if provider not in PROVIDERS:
        reasons.append("provider is unsupported or unknown")
    for field in ("request_id", "source_project", "target_project", "source_branch", "target_branch", "author"):
        if not _nonempty(request.get(field)):
            reasons.append(f"request {field} is missing")
    if request.get("state") != "open":
        reasons.append("change request is not positively verified as open")
    if request.get("draft") is not False:
        reasons.append("change request is draft or readiness is unknown")
    allowed = policy.get("allowed_target_branches")
    if not isinstance(allowed, list) or not allowed or not all(_nonempty(x) for x in allowed):
        reasons.append("allowed target branch policy is missing or invalid")
    elif request.get("target_branch") not in allowed:
        reasons.append("target branch is not allowed by policy")
    expected_project = policy.get("expected_target_project")
    if _nonempty(expected_project) and request.get("target_project") != expected_project:
        reasons.append("target project does not match policy")
    if reasons:
        return _status("blocked" if any("not " in r or "draft" in r for r in reasons) else "unknown", reasons)
    return _status("eligible", [])


def evaluate_branch(branch: Any, request: Any, evaluation_time: Any, max_age_seconds: Any) -> dict[str, Any]:
    if not isinstance(branch, dict) or not isinstance(request, dict):
        return _status("unknown", ["branch or request evidence is missing"])
    reasons: list[str] = []
    freshness = _freshness(branch.get("observed_at"), evaluation_time, max_age_seconds)
    if freshness == "stale":
        reasons.append("branch observation is stale")
    elif freshness == "unknown":
        reasons.append("branch observation freshness is unknown")
    for field in ("source_project", "source_branch", "source_sha", "target_project", "target_branch", "target_sha"):
        if not _nonempty(branch.get(field)):
            reasons.append(f"branch {field} is missing")
    if not _sha(branch.get("source_sha")) or not _sha(branch.get("target_sha")):
        reasons.append("source or target ref is not pinned to a full Git SHA")
    if branch.get("source_ref_exists") is not True or branch.get("target_ref_exists") is not True:
        reasons.append("source or target ref existence is not positively verified")
    if branch.get("source_project") != request.get("source_project") or branch.get("source_branch") != request.get("source_branch"):
        reasons.append("source ref identity does not match the change request")
    if branch.get("target_project") != request.get("target_project") or branch.get("target_branch") != request.get("target_branch"):
        reasons.append("target ref identity does not match the change request")
    if branch.get("source_sha") != request.get("expected_head_sha"):
        reasons.append("source SHA differs from the request's expected head SHA")
    if branch.get("target_sha") != request.get("expected_target_sha"):
        reasons.append("target SHA differs from the request's expected base SHA")
    if branch.get("comparison_consistent") is not True:
        reasons.append("ancestry/comparison evidence is missing or inconsistent")
    if not isinstance(branch.get("protected"), bool):
        reasons.append("branch protection evidence is missing or invalid")
    if reasons:
        if freshness == "stale" or any("differs" in r for r in reasons):
            return _status("stale", reasons)
        return _status("invalid" if any("does not match" in r or "not positively" in r for r in reasons) else "unknown", reasons)
    return _status("valid", [])


def evaluate_head(head: Any, request: Any, evaluation_time: Any, max_age_seconds: Any) -> dict[str, Any]:
    if not isinstance(head, dict) or not isinstance(request, dict):
        return _status("unknown", ["head or request evidence is missing"])
    reasons: list[str] = []
    expected_head = request.get("expected_head_sha")
    expected_base = request.get("expected_target_sha")
    if not _sha(expected_head) or not _sha(expected_base):
        return _status("unknown", ["expected immutable head/base SHA is missing or invalid"])
    if head.get("head_sha") != expected_head or head.get("base_sha") != expected_base:
        return _status("stale", ["observed head/base SHA does not match the change request"])
    required = head.get("required_checks")
    if not isinstance(required, list) or not required:
        return _status("missing", ["required-check inventory is missing or empty"])
    evidence = head.get("checks")
    if not isinstance(evidence, list):
        return _status("missing", ["check evidence inventory is missing"])
    by_name: dict[str, list[dict[str, Any]]] = {}
    for item in evidence:
        if isinstance(item, dict) and _nonempty(item.get("name")):
            by_name.setdefault(item["name"], []).append(item)
    states: list[str] = []
    expected_event = "pull_request" if request.get("provider") == "github" else "merge_request"
    for requirement in required:
        if not isinstance(requirement, dict) or not _nonempty(requirement.get("name")):
            reasons.append("required-check requirement is malformed")
            states.append("unknown")
            continue
        name = requirement["name"]
        matches = by_name.get(name, [])
        if not matches:
            reasons.append(f"required check {name!r} is missing")
            states.append("missing")
            continue
        if len(matches) != 1:
            reasons.append(f"required check {name!r} has ambiguous duplicate evidence")
            states.append("unknown")
            continue
        item = matches[0]
        if item.get("head_sha") != expected_head or item.get("base_sha") != expected_base:
            reasons.append(f"required check {name!r} is bound to another or unknown revision")
            states.append("stale")
            continue
        if item.get("repository") != request.get("target_project") or item.get("event") != expected_event:
            reasons.append(f"required check {name!r} has mismatched repository or provider event provenance")
            states.append("stale")
            continue
        expected_run_id = requirement.get("run_id")
        expected_attempt = requirement.get("run_attempt")
        valid_run_id = (
            isinstance(expected_run_id, int) and not isinstance(expected_run_id, bool) and expected_run_id > 0
        ) or _nonempty(expected_run_id)
        valid_attempt = isinstance(expected_attempt, int) and not isinstance(expected_attempt, bool) and expected_attempt > 0
        if not _nonempty(requirement.get("workflow_identity")) or item.get("workflow_identity") != requirement.get("workflow_identity"):
            reasons.append(f"required check {name!r} has mismatched workflow identity")
            states.append("stale")
            continue
        if not valid_run_id or not valid_attempt or item.get("run_id") != expected_run_id or item.get("run_attempt") != expected_attempt:
            reasons.append(f"required check {name!r} has stale, missing, or mismatched run/attempt evidence")
            states.append("stale")
            continue
        freshness = _freshness(item.get("observed_at"), evaluation_time, max_age_seconds)
        if freshness == "stale":
            reasons.append(f"required check {name!r} observation is stale")
            states.append("stale")
            continue
        if freshness == "unknown":
            reasons.append(f"required check {name!r} observation freshness is unknown")
            states.append("unknown")
            continue
        if item.get("status") != "completed":
            state = item.get("status") if item.get("status") in CHECK_STATES else "unknown"
            reasons.append(f"required check {name!r} is not completed successfully ({state})")
            states.append(state)
            continue
        conclusion = item.get("conclusion")
        if conclusion == "success":
            states.append("success")
        elif conclusion in CHECK_STATES:
            reasons.append(f"required check {name!r} concluded {conclusion}")
            states.append(conclusion)
        else:
            reasons.append(f"required check {name!r} has unknown conclusion")
            states.append("unknown")
    if not required:
        return _status("missing", ["required-check policy is empty"])
    if all(state == "success" for state in states) and not reasons:
        return _status("passed", [])
    # Preserve the most important evidence failure rather than collapsing it.
    for state in ("failure", "cancelled", "skipped", "neutral", "pending", "missing", "stale", "unknown"):
        if state in states:
            return _status(state, reasons)
    return _status("unknown", reasons or ["head evidence is incomplete"])


def evaluate(snapshot: Any) -> dict[str, Any]:
    if not isinstance(snapshot, dict) or snapshot.get("schema_version") != 1:
        raise GateInputError("input must be an object with schema_version: 1")
    request = snapshot.get("request")
    policy = snapshot.get("policy")
    evaluation_time = snapshot.get("evaluation_time")
    max_age_seconds = policy.get("max_evidence_age_seconds") if isinstance(policy, dict) else None
    capacity = evaluate_capacity(snapshot.get("capacity"), evaluation_time, max_age_seconds)
    request_result = evaluate_request(request, policy)
    branch_result = evaluate_branch(snapshot.get("branch"), request, evaluation_time, max_age_seconds)
    head_result = evaluate_head(snapshot.get("head"), request, evaluation_time, max_age_seconds)
    blockers = []
    if request_result["status"] != "eligible":
        blockers.append("request_policy")
    if branch_result["status"] != "valid":
        blockers.append("branch")
    if head_result["status"] != "passed":
        blockers.append("head_evidence")
    if capacity["status"] != "ready":
        blockers.append("capacity")
    overall = "pass" if not blockers else ("block" if any(
        result["status"] in ("blocked", "invalid", "failure", "cancelled")
        for result in (request_result, branch_result, head_result)
    ) else "defer")
    return {
        "schema_version": 1,
        "engine": "agnostic-layered-change-gates",
        "provider": request.get("provider") if isinstance(request, dict) else None,
        "capacity": capacity,
        "request_policy": request_result,
        "branch": branch_result,
        "head_evidence": head_result,
        "overall": overall,
        "blockers": blockers,
        "read_only": True,
        "provider_mutations": False,
        "approvals": False,
        "merges": False,
        "workflow_dispatches": False,
        "execution": "none",
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", required=True, type=Path)
    args = parser.parse_args()
    try:
        data = json.loads(args.input.read_text(encoding="utf-8"))
        report = evaluate(data)
    except (OSError, json.JSONDecodeError, GateInputError) as exc:
        print(f"layered-change-gates: {exc}", file=sys.stderr)
        return 2
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0 if report["overall"] == "pass" else 1


if __name__ == "__main__":
    raise SystemExit(main())
