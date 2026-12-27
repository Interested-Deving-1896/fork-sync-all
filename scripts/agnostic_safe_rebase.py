#!/usr/bin/env python3
"""Read-only deterministic planner for safe Git rebase candidates."""
from __future__ import annotations
import argparse, hashlib, json, sys
from pathlib import Path
from typing import Any

class SnapshotError(ValueError):
    pass

def nonempty(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())

def build_plan(snapshot: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(snapshot, dict) or snapshot.get("schema_version") != 1:
        raise SnapshotError("schema_version must be 1")
    for key in ("snapshot_id", "observed_at", "policy_revision", "repository"):
        if not nonempty(snapshot.get(key)):
            raise SnapshotError(f"{key} is required")
    if "/" not in snapshot["repository"]:
        raise SnapshotError("repository must be owner/name")
    incomplete = snapshot.get("incomplete_reasons")
    prs = snapshot.get("pull_requests")
    if not isinstance(incomplete, list) or any(not nonempty(x) for x in incomplete):
        raise SnapshotError("incomplete_reasons must contain non-empty strings")
    if not isinstance(prs, list):
        raise SnapshotError("pull_requests must be an array")
    seen, plans = set(), []
    for pr in prs:
        if not isinstance(pr, dict) or type(pr.get("number")) is not int or pr["number"] < 1:
            raise SnapshotError("each PR requires a positive integer number")
        if pr["number"] in seen:
            raise SnapshotError(f"duplicate PR number: {pr['number']}")
        seen.add(pr["number"])
        for key in ("base_repo", "base_ref", "base_sha", "head_repo", "head_ref", "head_sha"):
            if not nonempty(pr.get(key)):
                raise SnapshotError(f"PR #{pr['number']} missing {key}")
        for key in ("base_ahead_by", "head_ahead_by"):
            if type(pr.get(key)) is not int or pr[key] < 0:
                raise SnapshotError(f"PR #{pr['number']} requires non-negative {key}")
        relation = "unknown"
        if pr.get("comparison_consistent") is True:
            b, h = pr["base_ahead_by"], pr["head_ahead_by"]
            relation = ("identical" if b == h == 0 else
                        "head_behind_base" if b > 0 and h == 0 else
                        "head_ahead_of_base" if b == 0 and h > 0 else "diverged")
        reasons = []
        if incomplete: reasons.append("snapshot inventory is incomplete")
        if pr.get("state") != "open": reasons.append("PR is not verified open")
        if pr.get("draft") is not False: reasons.append("PR is draft or state is unknown")
        if pr["base_repo"] != pr["head_repo"]: reasons.append("cross-repository/fork head is not eligible")
        if pr.get("base_ref_exists") is not True or pr.get("head_ref_exists") is not True:
            reasons.append("base/head ref existence is not verified")
        if pr.get("comparison_consistent") is not True: reasons.append("ancestry comparison is inconsistent")
        if not nonempty(pr.get("merge_base_sha")): reasons.append("exact merge-base SHA is unavailable")
        if pr.get("protected") is not False: reasons.append("head protection is enabled or unknown")
        if pr.get("shared_branch") is not False: reasons.append("head branch is shared or ownership is unknown")
        if not isinstance(pr.get("branch_consumers"), list) or pr["branch_consumers"]:
            reasons.append("branch consumers are unknown or non-empty")
        if pr.get("signed_commits") is not False: reasons.append("signed-commit state is unknown or signatures would be invalidated")
        if pr.get("required_checks_state") != "success": reasons.append("required checks are not successful")
        if pr.get("review_state") != "approved": reasons.append("required review is not approved")
        if pr.get("provider_rebase_supported") is not True: reasons.append("provider rebase capability is unknown or unsupported")
        if not isinstance(pr.get("descendant_prs"), list) or pr["descendant_prs"]:
            reasons.append("stack descendants are unknown or require coordinated rebasing")
        if pr.get("mergeable_state") not in ("clean", "behind"): reasons.append("mergeability is not clean or conflict-free behind")
        if relation == "diverged": reasons.append("diverged history requires manual conflict review")
        if relation == "unknown": reasons.append("ancestry relationship is unknown")
        if relation in ("identical", "head_ahead_of_base"):
            status, operation, reasons = "already_current", "none", []
        elif relation == "diverged":
            status, operation = "conflict_review", "none"
        elif relation == "head_behind_base" and not reasons:
            status, operation = "planned_review", "rebase_head_onto_base"
        else:
            status, operation = "blocked", "none"
        plans.append({
            "pr": pr["number"], "status": status, "operation": operation,
            "relationship": relation, "expected_base_sha": pr["base_sha"],
            "expected_head_sha": pr["head_sha"], "merge_base_sha": pr.get("merge_base_sha"),
            "reasons": sorted(set(reasons)),
            "rewrites_commit_ids": operation != "none",
            "invalidates_ci": operation != "none",
            "lease_required": operation != "none",
            "requires_fresh_prewrite_read": operation != "none",
            "requires_authorization": operation != "none",
            "unconditional_force_push": False, "execution": "none"
        })
    plans.sort(key=lambda item: item["pr"])
    status = "incomplete" if incomplete else (
        "blocked" if any(p["status"] == "blocked" for p in plans) else
        "review_required" if any(p["status"] == "conflict_review" for p in plans) else "planned")
    report = {
        "schema_version": 1, "engine": "agnostic-safe-rebase",
        "repository": snapshot["repository"], "snapshot_id": snapshot["snapshot_id"],
        "observed_at": snapshot["observed_at"], "policy_revision": snapshot["policy_revision"],
        "status": status, "read_only": True, "plans": plans,
        "incomplete_reasons": sorted(set(incomplete)), "execution": "none",
        "provider_writes": False, "workflow_dispatches": False,
        "pr_merges": False, "mirror_propagation": False, "unconditional_force_push": False
    }
    canonical = json.dumps(report, sort_keys=True, separators=(",", ":")).encode()
    report["plan_digest"] = hashlib.sha256(canonical).hexdigest()
    return report

def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", required=True)
    parser.add_argument("--format", choices=("json", "markdown"), default="json")
    args = parser.parse_args()
    try:
        report = build_plan(json.loads(Path(args.input).read_text(encoding="utf-8")))
    except (OSError, json.JSONDecodeError, SnapshotError) as exc:
        print(f"agnostic-safe-rebase: {exc}", file=sys.stderr)
        return 2
    if args.format == "json":
        print(json.dumps(report, indent=2, sort_keys=True))
    else:
        print(f"# Agnostic safe rebase plan: {report['repository']}\n")
        print(f"Status: {report['status']} | Plan digest: {report['plan_digest']}\n")
        for item in report["plans"]:
            print(f"- PR #{item['pr']}: {item['status']} — {item['operation']} — {item['relationship']}")
            for reason in item["reasons"]:
                print(f"  - {reason}")
        print("\nRead-only plan; no execution occurred.")
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
