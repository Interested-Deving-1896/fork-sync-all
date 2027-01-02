#!/usr/bin/env python3
"""Offline, proposal-only planner for KDE-style Bugzilla maintenance signals."""

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path


def load_json(path):
    with Path(path).open(encoding="utf-8") as handle:
        return json.load(handle)


def _version_tuple(value):
    if not isinstance(value, str):
        return None
    parts = value.split(".")
    if not parts or any(not part.isdigit() for part in parts):
        return None
    return tuple(int(part) for part in parts)


def _recommend(report, policy):
    rules = policy["rules"]
    report_id = report.get("id")
    if report_id is None:
        return []
    results = []
    summary = str(report.get("summary", "")).casefold()
    status = str(report.get("status", "")).upper()
    product = str(report.get("product", "")).casefold()
    comments = report.get("comments_count")

    def add(rule_id, suggestion, evidence):
        results.append({
            "report_id": report_id,
            "rule_id": rule_id,
            "suggestion": suggestion,
            "evidence": evidence,
            "disposition": "human_review_required",
            "executed": False
        })

    # KDE's original NEEDSINFO flow is two-stage: reminder, then closure only
    # after the bot reminder itself has remained unanswered.
    if status == "NEEDSINFO":
        if report_id in rules["needsinfo_protected_legacy_ids"]:
            return results
        if (product in [x.casefold() for x in rules["needsinfo_reporter_reply_products"]]
                and report.get("reporter_commented_since_status_change") is True):
            add("bugzilla.needsinfo.reporter_replied", "review_revert_to_unconfirmed",
                {"product": product, "reporter_commented_since_status_change": True})
            return results
        status_age = report.get("status_changed_days")
        comment_age = report.get("last_comment_days")
        age = comment_age if isinstance(comment_age, int) else status_age
        remind_after = rules["needsinfo_remind_after_days"]
        close_after = rules["needsinfo_close_after_reminder_days"]
        legacy_after = rules["needsinfo_legacy_ignore_days"]
        if isinstance(status_age, int) and status_age >= remind_after and isinstance(age, int):
            if age >= legacy_after:
                return results
            if age >= close_after and report.get("last_comment_by_bot") is True:
                add("bugzilla.needsinfo.unanswered_after_reminder", "review_close_worksforme",
                    {"status_changed_days": status_age, "last_comment_days": age,
                     "last_comment_by_bot": True, "close_after_days": close_after})
            elif age >= remind_after and report.get("last_comment_by_bot") is not True:
                add("bugzilla.needsinfo.reminder_due", "review_send_reminder",
                    {"status_changed_days": status_age, "last_comment_days": age,
                     "remind_after_days": remind_after})
        return results

    # Quick-bot signals are deliberately conservative: recent, low-comment
    # reports only; excluded products and existing/manual decisions are kept.
    change_hours = report.get("last_change_hours")
    if status == "UNCONFIRMED" and isinstance(change_hours, (int, float)):
        crash_terms = [term for term in rules["crash_title_terms"] if term.casefold() in summary]
        if (crash_terms and product not in [x.casefold() for x in rules["crash_excluded_products"]]
                and change_hours <= rules["crash_scan_window_hours"]
                and isinstance(comments, int) and comments <= rules["crash_max_comments"]
                and str(report.get("severity", "")).casefold() != "crash"):
            add("bugzilla.title.crash_signal", "review_severity_crash",
                {"matched_terms": crash_terms, "comments_count": comments,
                 "last_change_hours": change_hours, "summary": report.get("summary", "")})

        wishlist_terms = [term for term in rules["wishlist_title_terms"] if term.casefold() in summary]
        if (wishlist_terms and product not in [x.casefold() for x in rules["wishlist_excluded_products"]]
                and change_hours <= rules["wishlist_scan_window_hours"]
                and isinstance(comments, int) and comments <= rules["wishlist_max_comments"]
                and str(report.get("severity", "")).casefold() != "wishlist"):
            add("bugzilla.title.wishlist_signal", "review_severity_wishlist",
                {"matched_terms": wishlist_terms, "comments_count": comments,
                 "last_change_hours": change_hours, "summary": report.get("summary", "")})

        dupes = report.get("verified_duplicate_count")
        limits = rules["duplicate_priority_thresholds"]
        if (isinstance(dupes, int) and dupes >= limits["high"]
                and isinstance(comments, int) and comments >= rules["duplicate_priority_min_comments"]
                and change_hours <= rules["duplicate_priority_scan_window_hours"]
                and str(report.get("priority", "")).upper() != "VHI"
                and report.get("last_priority_change_by_human") is False):
            level = "very_high" if dupes >= limits["very_high"] else "high"
            add("bugzilla.duplicates.priority_signal", "review_priority_change",
                {"verified_duplicate_count": dupes, "suggested_level": level,
                 "last_priority_change_by_human": False})

    matrix = policy.get("support_matrix", {})
    version = report.get("version")
    matrix_product = matrix.get("product")
    protected = matrix.get("protected_versions", [])
    if (version not in protected and (matrix_product is None or product == str(matrix_product).casefold())):
        if version in matrix.get("unsupported_versions", []):
            add("product.version.unsupported", "review_support_policy",
                {"product": report.get("product"), "version": version,
                 "source": "project_support_matrix"})
        else:
            current_version = _version_tuple(version)
            oldest_version = _version_tuple(matrix.get("oldest_supported_version"))
            almost_eol_version = _version_tuple(matrix.get("almost_eol_version"))
            if current_version and oldest_version and current_version < oldest_version:
                if almost_eol_version and current_version >= almost_eol_version:
                    add("product.version.almost_eol", "review_upgrade_nudge",
                        {"product": report.get("product"), "version": version,
                         "almost_eol_version": matrix.get("almost_eol_version"),
                         "oldest_supported_version": matrix.get("oldest_supported_version")})
                else:
                    add("product.version.unsupported", "review_unsupported_version_closure",
                        {"product": report.get("product"), "version": version,
                         "oldest_supported_version": matrix.get("oldest_supported_version")})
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
