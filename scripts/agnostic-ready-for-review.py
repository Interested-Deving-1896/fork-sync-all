#!/usr/bin/env python3
"""Evaluate exact-head evidence for a draft PR/MR becoming ready for review.

This is an offline policy evaluator. It never calls a forge or changes PR/MR state.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from datetime import datetime, timezone

SHA = re.compile(r"^[0-9a-f]{40}$")
CHECK_STATES = {"success", "failure", "pending", "cancelled", "skipped", "neutral"}
REQUIRED = {"schema_version", "provider", "repository", "change", "evidence", "authorization"}
class EvidenceError(ValueError):
    pass


def nonempty(value, field):
    if not isinstance(value, str) or not value.strip():
        raise EvidenceError(f"{field} must be a non-empty string")


def validate(data):
    if not isinstance(data, dict) or set(data) != REQUIRED:
        raise EvidenceError("input must contain exactly: " + ", ".join(sorted(REQUIRED)))
    if type(data["schema_version"]) is not int or data["schema_version"] != 1:
        raise EvidenceError("schema_version must be integer 1")
    if not isinstance(data["provider"], str) or data["provider"] not in {"github", "gitlab"}:
        raise EvidenceError("provider must be github or gitlab")
    nonempty(data["repository"], "repository")
    change = data["change"]
    if not isinstance(change, dict) or set(change) != {"number", "url", "state", "draft", "base_sha", "head_sha", "title", "description", "diff_present", "linked_work_item"}:
        raise EvidenceError("change fields are invalid")
    if type(change["number"]) is not int or change["number"] < 1:
        raise EvidenceError("change.number must be a positive integer")
    for field in ("url", "state", "title", "description"):
        nonempty(change[field], "change." + field)
    if change["state"] not in {"open", "closed"} or type(change["draft"]) is not bool:
        raise EvidenceError("change.state/draft is invalid")
    for field in ("base_sha", "head_sha"):
        if not isinstance(change[field], str) or not SHA.fullmatch(change[field]):
            raise EvidenceError("change." + field + " must be a full lowercase 40-character SHA")
    if type(change["diff_present"]) is not bool or type(change["linked_work_item"]) is not bool:
        raise EvidenceError("diff_present and linked_work_item must be booleans")
    evidence = data["evidence"]
    if not isinstance(evidence, dict) or set(evidence) != {"observed_head_sha", "observed_at", "checks", "tests_passed", "description_complete", "scope_reviewed", "blocking_findings"}:
        raise EvidenceError("evidence fields are invalid")
    if evidence["observed_head_sha"] != change["head_sha"]:
        raise EvidenceError("evidence is not bound to the current head SHA")
    nonempty(evidence["observed_at"], "evidence.observed_at")
    try:
        observed = datetime.fromisoformat(evidence["observed_at"].replace("Z", "+00:00"))
    except ValueError as exc:
        raise EvidenceError("evidence.observed_at must be ISO-8601") from exc
    if observed.tzinfo is None:
        raise EvidenceError("evidence.observed_at must include a timezone")
    if not isinstance(evidence["checks"], list) or not evidence["checks"]:
        raise EvidenceError("evidence.checks must be a non-empty array")
    for index, check in enumerate(evidence["checks"]):
        if not isinstance(check, dict) or set(check) != {"name", "state", "required"}:
            raise EvidenceError(f"checks[{index}] fields are invalid")
        nonempty(check["name"], f"checks[{index}].name")
        if not isinstance(check["state"], str) or check["state"] not in CHECK_STATES or type(check["required"]) is not bool:
            raise EvidenceError(f"checks[{index}] state/required is invalid")
    for field in ("tests_passed", "description_complete", "scope_reviewed"):
        if type(evidence[field]) is not bool:
            raise EvidenceError("evidence." + field + " must be boolean")
    if not isinstance(evidence["blocking_findings"], list) or any(not isinstance(x, str) or not x.strip() for x in evidence["blocking_findings"]):
        raise EvidenceError("evidence.blocking_findings must be an array of non-empty strings")
    auth = data["authorization"]
    if not isinstance(auth, dict) or set(auth) != {"recorded", "operation_scope"}:
        raise EvidenceError("authorization fields are invalid")
    if type(auth["recorded"]) is not bool:
        raise EvidenceError("authorization.recorded must be boolean")
    if auth["operation_scope"] is not None and (not isinstance(auth["operation_scope"], str) or not auth["operation_scope"].strip()):
        raise EvidenceError("authorization.operation_scope must be null or non-empty string")
    return change, evidence, auth


def evaluate(data):
    change, evidence, auth = validate(data)
    failures = [c["name"] for c in evidence["checks"] if c["required"] and c["state"] == "failure"]
    pending = [c["name"] for c in evidence["checks"] if c["required"] and c["state"] != "success"]
    blockers = []
    if not change["diff_present"]: blockers.append("change diff is unavailable")
    if not change["linked_work_item"]: blockers.append("no linked work item or explicit rationale")
    if not evidence["description_complete"]: blockers.append("change description is incomplete")
    if not evidence["scope_reviewed"]: blockers.append("scope review is incomplete")
    if not evidence["tests_passed"]: blockers.append("test evidence is not passing")
    if evidence["blocking_findings"]: blockers.extend(evidence["blocking_findings"])
    blockers.extend("required check failed: " + name for name in failures)
    if change["state"] != "open" or change["draft"] is not True:
        verdict = "excluded"
    elif blockers:
        verdict = "not_ready"
    elif pending:
        verdict = "waiting"
    else:
        verdict = "ready_for_review"
    # The evaluator can recommend an operation but cannot execute it. #1011
    # authorization must explicitly cover this exact operation at execution time.
    action = "mark_ready_for_review" if verdict == "ready_for_review" else "none"
    return {
        "schema_version": 1,
        "report_type": "fsa_ready_for_review_evidence",
        "provider": data["provider"],
        "repository": data["repository"],
        "change_number": change["number"],
        "change_url": change["url"],
        "base_sha": change["base_sha"],
        "head_sha": change["head_sha"],
        "verdict": verdict,
        "blocking_reasons": blockers,
        "pending_required_checks": pending,
        "recommended_action": action,
        "execution_enabled": False,
        "authorization_recorded": auth["recorded"],
        "authorization_scope": auth["operation_scope"],
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "limitations": [
            "Evidence is supplied by a caller; this evaluator does not independently collect or authenticate provider data.",
            "The report is stale if the change head SHA changes or its evidence freshness expires.",
            "A ready_for_review verdict is not an approval, merge-readiness verdict, merge authorization, or provider mutation.",
            "A separate operation-bound #1011 authorization and provider-specific executor are required to change draft state."
        ]
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("evidence", type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    try:
        report = evaluate(json.loads(args.evidence.read_text(encoding="utf-8")))
        rendered = json.dumps(report, indent=2, sort_keys=True) + "\n"
        if args.output: args.output.write_text(rendered, encoding="utf-8")
        else: sys.stdout.write(rendered)
        return 0
    except (OSError, json.JSONDecodeError, EvidenceError) as exc:
        print(f"fsa-ready-for-review: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
