#!/usr/bin/env python3
"""Offline, proposal-only Bugzilla maintenance planner."""

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path


def load_json(path):
    with Path(path).open(encoding="utf-8") as handle:
        return json.load(handle)


def _recommend(report, policy):
    rules = policy["rules"]
    report_id = report.get("id")
    if report_id is None:
        return []
    results = []
    summary = str(report.get("summary", "")).casefold()
    status = str(report.get("status", "")).upper()

    def add(rule_id, suggestion, evidence):
        results.append({
            "report_id": report_id,
            "rule_id": rule_id,
            "suggestion": suggestion,
            "evidence": evidence,
            "disposition": "human_review_required",
            "executed": False
        })

    age = report.get("last_change_days")
    threshold = rules["waiting_for_info_days"]
    if status == "WAITINGFORINFO" and isinstance(age, int) and age >= threshold:
        add("bugzilla.waiting_for_info.stale", "review_for_reminder_or_closure",
            {"status": status, "last_change_days": age, "threshold_days": threshold})

    crash = [term for term in rules["crash_title_terms"] if term.casefold() in summary]
    if crash:
        add("bugzilla.title.crash_signal", "review_severity_crash",
            {"matched_terms": crash, "summary": report.get("summary", "")})

    wishlist = [term for term in rules["wishlist_title_terms"] if term.casefold() in summary]
    if wishlist:
        add("bugzilla.title.wishlist_signal", "review_severity_wishlist",
            {"matched_terms": wishlist, "summary": report.get("summary", "")})

    dupes = report.get("duplicate_count")
    limits = rules["duplicate_priority_thresholds"]
    if isinstance(dupes, int) and dupes >= limits["high"]:
        level = "very_high" if dupes >= limits["very_high"] else "high"
        add("bugzilla.duplicates.priority_signal", "review_priority_change",
            {"duplicate_count": dupes, "suggested_level": level})

    matrix = policy.get("support_matrix", {})
    version = report.get("version")
    if version in matrix.get("unsupported_versions", []):
        add("product.version.unsupported", "review_support_policy",
            {"product": report.get("product"), "version": version,
             "source": "project_support_matrix"})
    return results


def plan(reports, policy):
    if policy.get("schema_version") != 1:
        raise ValueError("unsupported policy schema_version")
    if policy.get("enabled") is not False or policy.get("mode") != "dry_run":
        raise ValueError("only disabled dry_run policies are accepted")
    mutation = policy.get("mutation_policy", {})
    if mutation.get("allow_remote_writes") is not False:
        raise ValueError("remote writes must remain disabled")
    if mutation.get("require_human_approval") is not True:
        raise ValueError("human approval must be required")
    recommendations = []
    for report in reports:
        if not isinstance(report, dict):
            raise ValueError("each report must be an object")
        recommendations.extend(_recommend(report, policy))
    return {
        "schema_version": 1,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "mode": "dry_run",
        "executed": False,
        "recommendations": recommendations
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--policy", required=True)
    parser.add_argument("--input", required=True)
    args = parser.parse_args()
    print(json.dumps(plan(load_json(args.input), load_json(args.policy)),
                     indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
