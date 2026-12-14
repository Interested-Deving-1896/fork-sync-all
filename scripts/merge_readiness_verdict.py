#!/usr/bin/env python3
"""Offline, deterministic and non-authorizing merge-readiness assessment."""
from __future__ import annotations
import argparse, hashlib, json, sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

VERSION = "0.1.0"
VERDICTS = ("ready_for_merge_review", "not_ready", "blocked", "draft", "indeterminate")

class AssessmentError(ValueError):
    """Malformed or ambiguous assessment snapshot."""

def _time(value: str, field: str) -> datetime:
    if not isinstance(value, str) or not value:
        raise AssessmentError(f"{field} must be an ISO-8601 timestamp")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise AssessmentError(f"{field} is not a valid ISO-8601 timestamp") from exc
    if parsed.tzinfo is None:
        raise AssessmentError(f"{field} must include a timezone")
    return parsed.astimezone(timezone.utc)

def _fresh(value: str | None, evaluated_at: datetime, max_age: int, field: str) -> bool:
    observed = _time(value or "", field)
    age = (evaluated_at - observed).total_seconds()
    if age < 0:
        raise AssessmentError(f"{field} is later than evaluated_at")
    return age <= max_age

def _sha(value: Any, field: str) -> str:
    if not isinstance(value, str) or len(value) != 40 or any(c not in "0123456789abcdefABCDEF" for c in value):
        raise AssessmentError(f"{field} must be a full 40-character commit SHA")
    return value.lower()

def _object(value: Any, field: str) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise AssessmentError(f"{field} must be an object")
    return value

def _string_list(value: Any, field: str) -> list[str]:
    if not isinstance(value, list) or any(not isinstance(item, str) for item in value):
        raise AssessmentError(f"{field} must be an array of strings")
    return value

def _nonnegative_int(value: Any, field: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise AssessmentError(f"{field} must be a non-negative integer")
    return value

def _assess_one(pr: dict[str, Any], batch_complete: bool, evaluated_at: datetime, max_age: int) -> dict[str, Any]:
    repository, number = pr.get("repository"), pr.get("number")
    identity = f"{repository or '?'}#{number or '?'}"
    blockers, gaps, evidence = [], [], []
    uncertain = not batch_complete
    if not isinstance(repository, str) or "/" not in repository:
        raise AssessmentError(f"{identity}: repository must be owner/name")
    if isinstance(number, bool) or not isinstance(number, int) or number < 1:
        raise AssessmentError(f"{identity}: number must be a positive integer")
    if pr.get("state") != "open":
        blockers.append("pull request is not open")
    if pr.get("draft") is True:
        return {"repository": repository, "number": number, "url": pr.get("url"), "verdict": "draft",
                "blockers": ["pull request is draft"], "missing_evidence": gaps, "evidence_refs": evidence}
    base_sha = _sha(_object(pr.get("base"), f"{identity}.base").get("sha"), f"{identity}.base.sha")
    head_sha = _sha(_object(pr.get("head"), f"{identity}.head").get("sha"), f"{identity}.head.sha")
    mergeability = _object(pr.get("mergeability"), f"{identity}.mergeability")
    mergeability_head = mergeability.get("observed_head_sha")
    if not isinstance(mergeability_head, str) or mergeability_head.lower() != head_sha:
        uncertain = True
        gaps.append("mergeability observation is not bound to current head SHA")
    elif not _fresh(mergeability.get("observed_at"), evaluated_at, max_age, f"{identity}.mergeability.observed_at"):
        uncertain = True
        gaps.append("mergeability evidence is stale")
    if isinstance(mergeability.get("evidence_ref"), str) and mergeability["evidence_ref"]:
        evidence.append(mergeability["evidence_ref"])
    else:
        uncertain = True
        gaps.append("mergeability evidence reference is missing")
    if mergeability.get("state") == "conflicting": blockers.append("GitHub reports a merge conflict")
    elif mergeability.get("state") != "mergeable":
        uncertain = True
        gaps.append("mergeability is unknown")
    checks = _object(pr.get("checks"), f"{identity}.checks")
    check_head = checks.get("head_sha")
    if not isinstance(check_head, str) or check_head.lower() != head_sha:
        uncertain = True
        gaps.append("check inventory is not bound to current head SHA")
    if checks.get("coverage_complete") is not True:
        uncertain = True
        gaps.append("required-check inventory is incomplete")
    check_items = checks.get("items")
    if not isinstance(check_items, list) or any(not isinstance(item, dict) for item in check_items):
        raise AssessmentError(f"{identity}.checks.items must be an array of objects")
    required_checks = [item for item in check_items if item.get("required") is True]
    if not required_checks:
        uncertain = True
        gaps.append("authoritative required-check set was not supplied")
    for check in required_checks:
        name = check.get("name") or "unnamed required check"
        item_head = check.get("head_sha")
        if not isinstance(item_head, str) or item_head.lower() != head_sha:
            uncertain = True
            gaps.append(f"{name}: evidence is for a different head SHA")
            continue
        if not _fresh(check.get("observed_at"), evaluated_at, max_age, f"{identity}.checks.{name}.observed_at"):
            uncertain = True
            gaps.append(f"{name}: check evidence is stale")
        if isinstance(check.get("evidence_ref"), str) and check["evidence_ref"]:
            evidence.append(check["evidence_ref"])
        else:
            uncertain = True
            gaps.append(f"{name}: evidence reference is missing")
        status = check.get("status")
        if status in ("failure", "cancelled"): blockers.append(f"{name}: required check {status}")
        elif status != "success":
            gaps.append(f"{name}: required check is {status or 'unknown'}")
            if status in (None, "unknown"): uncertain = True
    reviews = _object(pr.get("reviews"), f"{identity}.reviews")
    review_head = reviews.get("observed_head_sha")
    if not isinstance(review_head, str) or review_head.lower() != head_sha:
        uncertain = True
        gaps.append("review inventory is not bound to current head SHA")
    if reviews.get("coverage_complete") is not True:
        uncertain = True
        gaps.append("review inventory is incomplete")
    if not isinstance(reviews.get("changes_requested"), bool):
        raise AssessmentError(f"{identity}.reviews.changes_requested must be a boolean")
    if reviews["changes_requested"]: blockers.append("a review requests changes")
    required_approvals, approvals = reviews.get("required_approvals"), reviews.get("approvals", 0)
    approvals = _nonnegative_int(approvals, f"{identity}.reviews.approvals")
    if required_approvals is None:
        uncertain = True
        gaps.append("required approval policy is unknown")
    else:
        required_approvals = _nonnegative_int(required_approvals, f"{identity}.reviews.required_approvals")
        if approvals < required_approvals: gaps.append(f"approval threshold not met ({approvals}/{required_approvals})")
    unresolved = reviews.get("unresolved_threads")
    if unresolved is None:
        uncertain = True
        gaps.append("unresolved review-thread inventory is unknown")
    else:
        unresolved = _nonnegative_int(unresolved, f"{identity}.reviews.unresolved_threads")
        if unresolved > 0: blockers.append(f"{unresolved} unresolved review thread(s)")
    if not reviews.get("observed_at"):
        uncertain = True
        gaps.append("review evidence timestamp is missing")
    elif not _fresh(reviews["observed_at"], evaluated_at, max_age, f"{identity}.reviews.observed_at"):
        uncertain = True
        gaps.append("review evidence is stale")
    if isinstance(reviews.get("evidence_ref"), str) and reviews["evidence_ref"]:
        evidence.append(reviews["evidence_ref"])
    else:
        uncertain = True
        gaps.append("review evidence reference is missing")
    policy = _object(pr.get("policy"), f"{identity}.policy")
    if policy.get("status") == "unsatisfied": blockers.append("supplied branch-protection/ruleset policy is unsatisfied")
    elif policy.get("status") != "satisfied":
        uncertain = True
        gaps.append("branch-protection/ruleset evidence is unknown")
    elif not policy.get("observed_at"):
        uncertain = True
        gaps.append("branch-protection/ruleset evidence timestamp is missing")
    elif not _fresh(policy["observed_at"], evaluated_at, max_age, f"{identity}.policy.observed_at"):
        uncertain = True
        gaps.append("branch-protection/ruleset evidence is stale")
    if isinstance(policy.get("evidence_ref"), str) and policy["evidence_ref"]:
        evidence.append(policy["evidence_ref"])
    else:
        uncertain = True
        gaps.append("branch-protection/ruleset evidence reference is missing")
    blockers.extend("dependency: " + item for item in _string_list(pr.get("dependency_blockers", []), f"{identity}.dependency_blockers"))
    verdict = "blocked" if blockers else "indeterminate" if uncertain else "not_ready" if gaps else "ready_for_merge_review"
    return {"repository": repository, "number": number, "url": pr.get("url"), "base_sha": base_sha, "head_sha": head_sha,
            "verdict": verdict, "blockers": sorted(set(blockers)), "missing_evidence": sorted(set(gaps)),
            "evidence_refs": sorted(set(evidence))}

def evaluate(snapshot: dict[str, Any], max_age_seconds: int = 86400) -> dict[str, Any]:
    snapshot = _object(snapshot, "input")
    if snapshot.get("schema_version") != 1: raise AssessmentError("schema_version must be 1")
    if isinstance(max_age_seconds, bool) or not isinstance(max_age_seconds, int) or max_age_seconds < 0:
        raise AssessmentError("max_age_seconds must be a non-negative integer")
    evaluated_at = _time(snapshot.get("evaluated_at"), "evaluated_at")
    coverage = snapshot.get("coverage")
    if not isinstance(coverage, dict) or not isinstance(coverage.get("complete"), bool):
        raise AssessmentError("coverage.complete must be a boolean")
    inspected = _string_list(coverage.get("inspected_sources"), "coverage.inspected_sources")
    uninspected = _string_list(coverage.get("uninspected_sources"), "coverage.uninspected_sources")
    _string_list(coverage.get("limitations"), "coverage.limitations")
    if coverage["complete"] and uninspected:
        raise AssessmentError("coverage cannot be complete while uninspected_sources is non-empty")
    prs = snapshot.get("pull_requests")
    if not isinstance(prs, list) or not prs: raise AssessmentError("pull_requests must be a non-empty array")
    seen, results = set(), []
    for pr in prs:
        if not isinstance(pr, dict): raise AssessmentError("each pull request entry must be an object")
        candidate_number = pr.get("number")
        if isinstance(candidate_number, bool) or not isinstance(candidate_number, int) or candidate_number < 1:
            raise AssessmentError("pull request number must be a positive integer")
        key = (str(pr.get("repository", "")), candidate_number)
        if key in seen: raise AssessmentError(f"duplicate pull request identity: {key[0]}#{key[1]}")
        seen.add(key)
        results.append(_assess_one(pr, coverage["complete"], evaluated_at, max_age_seconds))
    counts = {name: sum(item["verdict"] == name for item in results) for name in VERDICTS}
    report = {"assessment_id": snapshot.get("assessment_id"), "evaluated_at": snapshot["evaluated_at"],
              "evaluator_version": VERSION, "read_only": True, "authorization_granted": False,
              "merge_performed": False, "coverage": coverage, "summary": {"total": len(results), "verdict_counts": counts},
              "pull_requests": results}
    canonical = json.dumps(report, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    report["sha256"] = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
    return report

def render_markdown(report: dict[str, Any]) -> str:
    lines = ["# Agnostic Merge-Readiness Verdict", "", f'- Assessment: {report["assessment_id"]}',
             f'- Evaluated at: {report["evaluated_at"]}', f'- Scope: {report["summary"]["total"]} individually assessed PR(s)',
             f'- Coverage complete: {report["coverage"]["complete"]}',
             f'- Read-only: {report["read_only"]}; authorization granted: {report["authorization_granted"]}; merge performed: {report["merge_performed"]}',
             "", "| PR | Verdict | Blockers | Missing evidence |", "|---|---|---|---|"]
    for item in report["pull_requests"]:
        lines.append(f'| {item["repository"]}#{item["number"]} | {item["verdict"]} | {"; ".join(item["blockers"]) or "—"} | {"; ".join(item["missing_evidence"]) or "—"} |')
    lines.extend(["", f'- Report SHA-256: {chr(96)}{report["sha256"]}{chr(96)}', ""])
    return "\n".join(lines)

def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", required=True, type=Path)
    parser.add_argument("--format", choices=("json", "markdown"), default="json")
    parser.add_argument("--max-age-seconds", type=int, default=86400)
    args = parser.parse_args()
    try:
        report = evaluate(json.loads(args.input.read_text(encoding="utf-8")), args.max_age_seconds)
    except (OSError, json.JSONDecodeError, AssessmentError) as exc:
        print(f"assessment error: {exc}", file=sys.stderr)
        return 2
    print(render_markdown(report) if args.format == "markdown" else json.dumps(report, indent=2, sort_keys=True))
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
