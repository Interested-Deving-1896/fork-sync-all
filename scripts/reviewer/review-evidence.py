#!/usr/bin/env python3
"""Build a commit-bound, advisory FSA review evidence report.

This tool validates evidence structure and policy gates. It does not perform semantic
code review, grant GitHub approval, or authorize merge/deployment.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

SHA_RE = re.compile(r"^[0-9a-f]{40}$")
SEVERITIES = {"critical", "high", "medium", "low", "info"}
CHECK_STATES = {"success", "failure", "pending", "skipped", "cancelled", "neutral"}
REQUIRED = {"schema_version", "repository", "pull_request", "head_sha", "base_sha",
            "author", "checks", "tests", "findings", "governance"}


class EvidenceError(ValueError):
    """Raised when evidence is incomplete or malformed."""


def require_sha(value: Any, field: str) -> str:
    if not isinstance(value, str) or not SHA_RE.fullmatch(value):
        raise EvidenceError(f"{field} must be a full 40-character lowercase commit SHA")
    return value


def validate_evidence(data: Any) -> dict[str, Any]:
    if not isinstance(data, dict):
        raise EvidenceError("evidence root must be an object")
    missing = sorted(REQUIRED - data.keys())
    if missing:
        raise EvidenceError("missing required fields: " + ", ".join(missing))
    if isinstance(data["schema_version"], bool) or data["schema_version"] != 1:
        raise EvidenceError("unsupported schema_version")
    for field in ("repository", "author"):
        if not isinstance(data[field], str) or not data[field].strip():
            raise EvidenceError(f"{field} must be a non-empty string")
    pr = data["pull_request"]
    if not isinstance(pr, int) or isinstance(pr, bool) or pr < 1:
        raise EvidenceError("pull_request must be a positive integer")
    head = require_sha(data["head_sha"], "head_sha")
    base = require_sha(data["base_sha"], "base_sha")

    checks = data["checks"]
    if not isinstance(checks, list):
        raise EvidenceError("checks must be an array")
    for index, item in enumerate(checks):
        if not isinstance(item, dict) or not isinstance(item.get("name"), str) or not item["name"].strip():
            raise EvidenceError(f"checks[{index}] requires a non-empty name")
        if not isinstance(item.get("state"), str) or item["state"] not in CHECK_STATES:
            raise EvidenceError(f"checks[{index}].state is invalid")

    tests = data["tests"]
    if not isinstance(tests, dict) or not isinstance(tests.get("executed"), bool):
        raise EvidenceError("tests.executed must be boolean")
    if tests["executed"] and (not isinstance(tests.get("result"), str) or tests["result"] not in {"passed", "failed"}):
        raise EvidenceError("executed tests require result=passed or failed")
    if not tests["executed"] and tests.get("result") not in {None, "not_run"}:
        raise EvidenceError("unexecuted tests must use result=not_run")

    findings = data["findings"]
    if not isinstance(findings, list):
        raise EvidenceError("findings must be an array")
    for index, finding in enumerate(findings):
        if not isinstance(finding, dict):
            raise EvidenceError(f"findings[{index}] must be an object")
        if not isinstance(finding.get("severity"), str) or finding["severity"] not in SEVERITIES:
            raise EvidenceError(f"findings[{index}].severity is invalid")
        for field in ("id", "title", "evidence"):
            if not isinstance(finding.get(field), str) or not finding[field].strip():
                raise EvidenceError(f"findings[{index}].{field} must be non-empty")
        if not isinstance(finding.get("confidence"), str) or finding["confidence"] not in {"low", "medium", "high"}:
            raise EvidenceError(f"findings[{index}].confidence is invalid")

    governance = data["governance"]
    if not isinstance(governance, dict):
        raise EvidenceError("governance must be an object")
    for field in ("authorization_recorded", "independent_human_review"):
        if not isinstance(governance.get(field), bool):
            raise EvidenceError(f"governance.{field} must be boolean")
    # Explicitly reject attempts to turn an advisory report into an approval signal.
    if governance.get("request_approval") is True or governance.get("authorize_merge") is True:
        raise EvidenceError("review evidence engine cannot request approval or authorize merge")

    return {"head_sha": head, "base_sha": base, "checks": checks, "tests": tests,
            "findings": findings, "governance": governance}


REVIEW_KINDS = {
    "code_quality", "security", "architecture", "dependencies", "licensing",
    "tests", "documentation", "policy_compliance", "provenance", "performance",
    "accessibility", "compatibility", "user_experience", "operational_readiness", "other"
}
REVIEW_MODES = {
    "static_analysis", "semantic_review", "evidence_audit", "specialist_review",
    "human_review", "ai_review", "combined"
}
REVIEW_SCOPES = {
    "changed_files", "pull_request_or_merge_request", "branch", "repository",
    "workflow", "release_candidate", "operation_plan"
}
REVIEW_OUTPUTS = {
    "findings", "inline_comments", "general_comment", "change_request",
    "approval_recommendation", "readiness_report", "evidence_report", "remediation_plan"
}
REQUIRED_ACTIONS = {
    "no_change", "comment", "inline_comment", "request_changes", "recommend_approval",
    "submit_approval", "branch_update", "commit_update", "rerun_validation",
    "respond_to_comments", "resolve_discussions", "request_independent_review",
    "assess_merge_readiness", "merge", "close"
}
ACTION_BOUNDARIES = {
    "no_change": "report_only",
    "assess_merge_readiness": "report_only",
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
    "no_change": "reviewer_engine",
    "assess_merge_readiness": "readiness_engine",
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



def validate_review_intent(value: Any) -> dict[str, Any] | None:
    if value is None:
        return None
    if not isinstance(value, dict):
        raise EvidenceError("review_intent must be an object")
    required = {
        "intent_version", "review_kinds", "review_mode", "review_scope", "expected_outputs",
        "required_actions", "completion_evidence"
    }
    if set(value) != required:
        missing = sorted(required - set(value))
        unknown = sorted(set(value) - required)
        details = []
        if missing:
            details.append("missing " + ", ".join(missing))
        if unknown:
            details.append("unknown " + ", ".join(unknown))
        raise EvidenceError("review_intent fields invalid: " + "; ".join(details))
    if value["intent_version"] != "1.0.0":
        raise EvidenceError("unsupported review_intent.intent_version")
    enum_fields = {
        "review_kinds": REVIEW_KINDS,
        "expected_outputs": REVIEW_OUTPUTS,
        "required_actions": REQUIRED_ACTIONS
    }
    for field, allowed in enum_fields.items():
        items = value[field]
        if not isinstance(items, list) or not items:
            raise EvidenceError(f"review_intent.{field} must be a non-empty array")
        if any(not isinstance(item, str) or item not in allowed for item in items):
            raise EvidenceError(f"review_intent.{field} contains an unsupported value")
        if len(items) != len(set(items)):
            raise EvidenceError(f"review_intent.{field} must not contain duplicates")
    if not isinstance(value["review_mode"], str) or value["review_mode"] not in REVIEW_MODES:
        raise EvidenceError("review_intent.review_mode is invalid")
    if not isinstance(value["review_scope"], str) or value["review_scope"] not in REVIEW_SCOPES:
        raise EvidenceError("review_intent.review_scope is invalid")
    evidence = value["completion_evidence"]
    if not isinstance(evidence, list) or not evidence:
        raise EvidenceError("review_intent.completion_evidence must be a non-empty array")
    if any(not isinstance(item, str) or not item.strip() or len(item) > 200 for item in evidence):
        raise EvidenceError("review_intent.completion_evidence entries must be non-empty strings of at most 200 characters")
    if len(evidence) != len(set(evidence)):
        raise EvidenceError("review_intent.completion_evidence must not contain duplicates")
    return value


def build_action_plan(review_intent: dict[str, Any] | None) -> list[dict[str, Any]]:
    if review_intent is None:
        return []
    return [
        {
            "action": action,
            "execution_boundary": ACTION_BOUNDARIES[action],
            "permitted_actor": ACTION_ACTORS[action],
            "performed_by_reviewer_engine": False
        }
        for action in review_intent["required_actions"]
    ]


def build_report(data: dict[str, Any]) -> dict[str, Any]:
    validated = validate_evidence(data)
    review_intent = validate_review_intent(data.get("review_intent"))
    action_plan = build_action_plan(review_intent)
    checks = validated["checks"]
    failures = [c["name"] for c in checks if c["state"] == "failure"]
    pending = [c["name"] for c in checks if c["state"] in {"pending", "cancelled", "skipped", "neutral"}]
    critical = [f for f in validated["findings"] if f["severity"] == "critical"]
    high = [f for f in validated["findings"] if f["severity"] == "high"]
    tests_failed = validated["tests"]["executed"] and validated["tests"]["result"] == "failed"
    if critical or failures or tests_failed:
        disposition = "block"
    elif high or pending or not validated["tests"]["executed"]:
        disposition = "needs_attention"
    else:
        disposition = "advisory_clear"
    # A clean automated report is never equivalent to independent human review.
    if not validated["governance"]["independent_human_review"]:
        merge_gate = "not_satisfied_independent_review_required"
    elif not validated["governance"]["authorization_recorded"]:
        merge_gate = "not_satisfied_authorization_record_required"
    else:
        merge_gate = "evidence_only_no_merge_authorization"
    return {
        "schema_version": 1,
        "report_type": "fsa_advisory_review_evidence",
        "repository": data["repository"],
        "pull_request": data["pull_request"],
        "head_sha": validated["head_sha"],
        "base_sha": validated["base_sha"],
        "review_engine": {"id": "fsa-agnostic-reviewer-evidence", "version": "0.2.0",
                          "mode": "deterministic-evidence-validation"},
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "disposition": disposition,
        "merge_gate": merge_gate,
        "counts": {"checks": len(checks), "check_failures": len(failures),
                   "check_pending_or_cancelled": len(pending),
                   "findings": len(validated["findings"]),
                   "critical_findings": len(critical), "high_findings": len(high)},
        "failed_checks": failures,
        "pending_checks": pending,
        "findings": validated["findings"],
        "tests": validated["tests"],
        "governance": validated["governance"],
        "review_intent_status": "declared" if review_intent is not None else "not_declared",
        "review_intent": review_intent,
        "required_action_plan": action_plan,
        "limitations": [
            "This report validates supplied evidence; it does not independently inspect the diff.",
            "A clean report is not an independent human approval or GitHub APPROVE review.",
            "The report is bound to the supplied head_sha and is stale if the PR head changes.",
            "No merge, deployment, release, provider write, or production activation is authorized."
        ],
        "approval": None,
        "merge_authorized": False
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("evidence", type=Path, help="JSON evidence input")
    parser.add_argument("--output", type=Path, help="write report to this path (default stdout)")
    args = parser.parse_args()
    try:
        data = json.loads(args.evidence.read_text(encoding="utf-8"))
        report = build_report(data)
        rendered = json.dumps(report, indent=2, sort_keys=True) + "\n"
        if args.output:
            args.output.write_text(rendered, encoding="utf-8")
        else:
            sys.stdout.write(rendered)
        return 0
    except (OSError, json.JSONDecodeError, EvidenceError) as exc:
        print(f"fsa-review-evidence: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
