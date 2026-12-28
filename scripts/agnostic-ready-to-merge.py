#!/usr/bin/env python3
"""Deterministic, offline, fail-closed evaluator for ARTM readiness registers.

No network access, credentials, repository writes, or merge operations occur.
The evaluator consumes a captured register and emits a normalized report.
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any



REVIEW_KINDS = {"code_quality", "security", "architecture", "dependencies", "licensing",
    "tests", "documentation", "policy_compliance", "provenance", "performance",
    "accessibility", "compatibility", "user_experience", "operational_readiness", "other"}
REVIEW_MODES = {"static_analysis", "semantic_review", "evidence_audit", "specialist_review",
    "human_review", "ai_review", "combined"}
REVIEW_SCOPES = {"changed_files", "pull_request_or_merge_request", "branch", "repository",
    "workflow", "release_candidate", "operation_plan"}
REVIEW_OUTPUTS = {"findings", "inline_comments", "general_comment", "change_request",
    "approval_recommendation", "readiness_report", "evidence_report", "remediation_plan"}
REQUIRED_ACTIONS = {"no_change", "comment", "inline_comment", "request_changes",
    "recommend_approval", "submit_approval", "branch_update", "commit_update",
    "rerun_validation", "respond_to_comments", "resolve_discussions",
    "request_independent_review", "assess_merge_readiness", "merge", "close"}
ACTION_BOUNDARIES = {
    "no_change": "report_only", "assess_merge_readiness": "report_only",
    "recommend_approval": "recommendation_only_never_provider_approval",
    "submit_approval": "eligible_human_reviewer_only_and_separate_authorization_required",
    "comment": "separate_operation_bound_1011_authorization_required",
    "inline_comment": "separate_operation_bound_1011_authorization_required",
    "request_changes": "separate_operation_bound_1011_authorization_required",
    "branch_update": "separate_1011_authorization_and_change_review_required",
    "commit_update": "separate_1011_authorization_and_change_review_required",
    "rerun_validation": "separate_operation_bound_1011_authorization_required",
    "respond_to_comments": "separate_operation_bound_1011_authorization_required",
    "resolve_discussions": "separate_operation_bound_1011_authorization_required",
    "request_independent_review": "separate_operation_bound_1011_authorization_required",
    "merge": "independent_human_approval_and_separate_1011_authorization_required",
    "close": "separate_operation_bound_1011_authorization_required"
}
ACTION_ACTORS = {
    "no_change": "reviewer_engine", "assess_merge_readiness": "readiness_engine",
    "recommend_approval": "reviewer_engine_recommendation_only",
    "submit_approval": "eligible_human_reviewer_only",
    "comment": "authorized_provider_executor_after_1011",
    "inline_comment": "authorized_provider_executor_after_1011",
    "request_changes": "authorized_provider_executor_after_1011",
    "branch_update": "authorized_change_executor_after_1011_and_review",
    "commit_update": "authorized_change_executor_after_1011_and_review",
    "rerun_validation": "authorized_workflow_executor_after_1011",
    "respond_to_comments": "authorized_human_or_agent_executor_after_1011",
    "resolve_discussions": "authorized_human_or_agent_executor_after_1011",
    "request_independent_review": "authorized_maintainer_or_reviewer_coordinator_after_1011",
    "merge": "authorized_human_maintainer_after_independent_approval_and_1011",
    "close": "authorized_human_or_provider_executor_after_1011"
}


def review_intent_fields(candidate: dict[str, Any]) -> tuple[str, dict[str, Any] | None, list[dict[str, Any]], str | None]:
    if "review_intent" not in candidate:
        return "not_declared", None, [], None
    intent = candidate["review_intent"]
    required = {"intent_version", "review_kinds", "review_mode", "review_scope",
                "expected_outputs", "required_actions", "completion_evidence"}
    if not isinstance(intent, dict) or set(intent) != required or intent.get("intent_version") != "1.0.0":
        return "invalid", None, [], "review_intent_invalid_shape_or_version"
    for field, allowed in (("review_kinds", REVIEW_KINDS),
                           ("expected_outputs", REVIEW_OUTPUTS),
                           ("required_actions", REQUIRED_ACTIONS)):
        values = intent.get(field)
        if (not isinstance(values, list) or not values or
                any(not isinstance(v, str) or v not in allowed for v in values) or
                len(values) != len(set(values))):
            return "invalid", None, [], f"review_intent_invalid_{field}"
    if intent.get("review_mode") not in REVIEW_MODES:
        return "invalid", None, [], "review_intent_invalid_review_mode"
    if intent.get("review_scope") not in REVIEW_SCOPES:
        return "invalid", None, [], "review_intent_invalid_review_scope"
    evidence = intent.get("completion_evidence")
    if (not isinstance(evidence, list) or not evidence or
            any(not isinstance(v, str) or not v.strip() or len(v) > 200 for v in evidence) or
            len(evidence) != len(set(evidence))):
        return "invalid", None, [], "review_intent_invalid_completion_evidence"
    plan = [{
        "action": action,
        "execution_boundary": ACTION_BOUNDARIES[action],
        "permitted_actor": ACTION_ACTORS[action],
        "performed_by_readiness_engine": False
    } for action in intent["required_actions"]]
    return "declared", intent, plan, None


def parse_time(value: Any) -> datetime | None:
    if not isinstance(value, str) or not value.strip():
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        return None
    return parsed.astimezone(timezone.utc)


def evaluate_candidate(candidate: dict[str, Any], now: datetime,
                       max_age_seconds: int, target_branch: str) -> dict[str, Any]:
    reasons: list[str] = []
    intent_status, intent, action_plan, intent_error = review_intent_fields(candidate)
    if intent_error:
        return result(candidate, "needs_attention", [intent_error])
    gates = candidate.get("gates")
    evidence = candidate.get("evidence")
    head_sha = candidate.get("head_sha")
    if candidate.get("state") != "open":
        return result(candidate, "excluded", ["candidate_not_open"])
    if candidate.get("draft") is not False:
        return result(candidate, "excluded", ["candidate_is_draft"])
    if candidate.get("base_branch") != target_branch:
        return result(candidate, "excluded", ["target_branch_out_of_scope"])
    if not isinstance(head_sha, str) or not head_sha.strip():
        return result(candidate, "needs_attention", ["head_sha_missing"])
    if not isinstance(candidate.get("base_sha"), str) or not candidate["base_sha"].strip():
        return result(candidate, "needs_attention", ["base_sha_missing"])
    if not isinstance(gates, list) or not gates:
        return result(candidate, "needs_attention", ["required_gates_missing"])
    if not isinstance(evidence, list) or not evidence:
        return result(candidate, "needs_attention", ["evidence_missing"])

    evidence_by_id = {
        item.get("evidence_id"): item for item in evidence
        if isinstance(item, dict) and isinstance(item.get("evidence_id"), str)
    }
    gate_states: list[str] = []
    for gate in gates:
        if not isinstance(gate, dict):
            reasons.append("gate_record_invalid")
            gate_states.append("unknown")
            continue
        gate_id = gate.get("gate_id")
        gate_result = gate.get("result")
        if gate_result == "fail":
            reasons.append(f"gate_failed:{gate_id}")
            gate_states.append("fail")
            continue
        if gate_result == "pending":
            reasons.append(f"gate_pending:{gate_id}")
            gate_states.append("pending")
            continue
        if gate_result == "unknown":
            reasons.append(f"gate_unknown:{gate_id}")
            gate_states.append("unknown")
            continue
        if gate_result == "not_applicable":
            gate_states.append("not_applicable")
            continue
        if gate_result != "pass":
            reasons.append(f"gate_result_unsupported:{gate_id}")
            gate_states.append("unknown")
            continue
        ids = gate.get("evidence_ids")
        if not isinstance(ids, list) or not ids:
            reasons.append(f"gate_evidence_missing:{gate_id}")
            gate_states.append("unknown")
            continue
        gate_valid = True
        for evidence_id in ids:
            item = evidence_by_id.get(evidence_id)
            if item is None:
                reasons.append(f"evidence_reference_missing:{gate_id}:{evidence_id}")
                gate_valid = False
                continue
            observed = parse_time(item.get("observed_at"))
            if observed is None:
                reasons.append(f"evidence_time_invalid:{evidence_id}")
                gate_valid = False
            elif (now - observed).total_seconds() < 0 or (now - observed).total_seconds() > max_age_seconds:
                reasons.append(f"evidence_stale_or_future:{evidence_id}")
                gate_valid = False
            if item.get("result") != "supports":
                reasons.append(f"evidence_not_supporting:{evidence_id}")
                gate_valid = False
            if item.get("source_sha") != head_sha:
                reasons.append(f"evidence_sha_mismatch:{evidence_id}")
                gate_valid = False
            if not isinstance(item.get("source"), str) or not item["source"].strip():
                reasons.append(f"evidence_source_missing:{evidence_id}")
                gate_valid = False
        gate_states.append("pass" if gate_valid else "unknown")

    if "fail" in gate_states:
        verdict = "not_ready"
    elif "pending" in gate_states:
        verdict = "waiting"
    elif reasons or "unknown" in gate_states:
        verdict = "needs_attention"
    elif not any(state == "pass" for state in gate_states):
        verdict = "needs_attention"
        reasons.append("no_affirmative_required_gate")
    else:
        verdict = "ready"
    return result(candidate, verdict, sorted(set(reasons)))


def result(candidate: dict[str, Any], verdict: str, reasons: list[str]) -> dict[str, Any]:
    return {
        "candidate_id": candidate.get("candidate_id"),
        "provider": candidate.get("provider"),
        "resource_id": candidate.get("resource_id"),
        "url": candidate.get("url"),
        "title": candidate.get("title"),
        "head_sha": candidate.get("head_sha"),
        "base_branch": candidate.get("base_branch"),
        "base_sha": candidate.get("base_sha"),
        "verdict": verdict,
        "reason_codes": reasons,
        "review_intent_status": review_intent_fields(candidate)[0],
        "review_intent": review_intent_fields(candidate)[1],
        "required_action_plan": review_intent_fields(candidate)[2],
    }


def evaluate_register(register: Any, now: datetime | None = None,
                      max_age_seconds: int = 3600) -> dict[str, Any]:
    now = now or datetime.now(timezone.utc)
    if not isinstance(register, dict):
        raise ValueError("register root must be an object")
    policy = register.get("target_branch_policy")
    if not isinstance(policy, dict):
        raise ValueError("target_branch_policy is required")
    target = policy.get("default_target")
    allowed = policy.get("allowed_targets")
    if not isinstance(target, str) or not target or not isinstance(allowed, list) or target not in allowed:
        raise ValueError("target branch policy is invalid")
    if max_age_seconds < 0:
        raise ValueError("max_age_seconds must be non-negative")
    candidates = register.get("candidates")
    if not isinstance(candidates, list):
        raise ValueError("candidates must be an array")
    assessed = [evaluate_candidate(c if isinstance(c, dict) else {}, now,
                                   max_age_seconds, target) for c in candidates]
    return {
        "schema_version": "1.0",
        "engine": "agnostic-ready-to-merge",
        "assessed_at": now.isoformat().replace("+00:00", "Z"),
        "target_branch": target,
        "candidate_count": len(assessed),
        "counts": {v: sum(item["verdict"] == v for item in assessed)
                   for v in ("ready", "not_ready", "waiting", "needs_attention", "excluded")},
        "candidates": assessed,
        "merge_authorized": False,
        "execution_enabled": False,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("register", help="Captured readiness-register JSON")
    parser.add_argument("--output", help="Write report to this path instead of stdout")
    parser.add_argument("--max-age-seconds", type=int, default=3600)
    args = parser.parse_args()
    try:
        data = json.loads(Path(args.register).read_text(encoding="utf-8"))
        report = evaluate_register(data, max_age_seconds=args.max_age_seconds)
    except (OSError, json.JSONDecodeError, ValueError) as exc:
        print(f"agnostic-ready-to-merge: rejected: {exc}", file=sys.stderr)
        return 2
    rendered = json.dumps(report, indent=2, sort_keys=True) + "\n"
    if args.output:
        Path(args.output).write_text(rendered, encoding="utf-8")
    else:
        sys.stdout.write(rendered)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
