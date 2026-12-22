#!/usr/bin/env python3
"""Provider-neutral, read-only Branch Synchronization Engine.

Consumes a revision-pinned branch/PR snapshot and emits a deterministic,
parent-first refresh plan. This first implementation deliberately has no
provider writer and cannot mutate refs or pull requests.
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import defaultdict, deque
from pathlib import Path
from typing import Any


class SnapshotError(ValueError):
    """Raised when snapshot structure is invalid or ambiguous."""


def _positive_int(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and value > 0


def _relationship(pr: dict[str, Any]) -> str:
    if pr.get("comparison_consistent") is not True:
        return "unknown"
    base_ahead = pr.get("base_ahead_by")
    head_ahead = pr.get("head_ahead_by")
    if not isinstance(base_ahead, int) or isinstance(base_ahead, bool):
        return "unknown"
    if not isinstance(head_ahead, int) or isinstance(head_ahead, bool):
        return "unknown"
    if base_ahead < 0 or head_ahead < 0:
        return "unknown"
    if base_ahead == 0 and head_ahead == 0:
        return "identical"
    if base_ahead > 0 and head_ahead == 0:
        return "head_behind_base"
    if base_ahead == 0 and head_ahead > 0:
        return "base_behind_head"
    return "diverged"


def _topology(prs: list[dict[str, Any]]) -> tuple[dict[int, int], list[dict[str, Any]]]:
    """Infer only unique same-repository parent edges from base-ref/head-ref identity."""
    heads: dict[tuple[str, str], list[int]] = defaultdict(list)
    by_number = {p["number"]: p for p in prs}
    for p in prs:
        heads[(p.get("head_repo"), p.get("head_ref"))].append(p["number"])
    parents: dict[int, int] = {}
    findings: list[dict[str, Any]] = []
    for p in prs:
        candidates = heads.get((p.get("base_repo"), p.get("base_ref")), [])
        candidates = [n for n in candidates if n != p["number"]]
        if len(candidates) == 1:
            parent = by_number[candidates[0]]
            parents[p["number"]] = parent["number"]
            if p.get("base_sha") != parent.get("head_sha"):
                findings.append({
                    "code": "stale_stack_parent",
                    "pr": p["number"],
                    "parent_pr": parent["number"],
                    "severity": "blocked",
                    "message": "Child PR base SHA does not match its parent PR head SHA.",
                })
        elif len(candidates) > 1:
            findings.append({
                "code": "ambiguous_stack_parent",
                "pr": p["number"],
                "severity": "blocked",
                "message": "Multiple open PRs provide the same base repository and branch.",
                "candidate_prs": sorted(candidates),
            })
    return parents, findings


def _topological_order(numbers: list[int], parents: dict[int, int]) -> tuple[list[int], list[int]]:
    children: dict[int, list[int]] = defaultdict(list)
    indegree = {n: 0 for n in numbers}
    for child, parent in parents.items():
        if child in indegree and parent in indegree:
            children[parent].append(child)
            indegree[child] += 1
    queue = deque(sorted(n for n, degree in indegree.items() if degree == 0))
    order: list[int] = []
    while queue:
        current = queue.popleft()
        order.append(current)
        for child in sorted(children[current]):
            indegree[child] -= 1
            if indegree[child] == 0:
                queue.append(child)
        queue = deque(sorted(queue))
    return order, sorted(set(numbers) - set(order))


def build_plan(snapshot: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(snapshot, dict):
        raise SnapshotError("snapshot must be a JSON object")
    if type(snapshot.get("schema_version")) is not int or snapshot.get("schema_version") != 1:
        raise SnapshotError("snapshot schema_version must be integer 1")
    snapshot_id = snapshot.get("snapshot_id")
    observed_at = snapshot.get("observed_at")
    if not isinstance(snapshot_id, str) or not snapshot_id:
        raise SnapshotError("snapshot_id is required for revision-pinned evidence")
    if not isinstance(observed_at, str) or not observed_at:
        raise SnapshotError("observed_at is required for revision-pinned evidence")
    repository = snapshot.get("repository")
    if not isinstance(repository, str) or "/" not in repository:
        raise SnapshotError("snapshot repository must be owner/name")
    raw_prs = snapshot.get("pull_requests")
    if not isinstance(raw_prs, list):
        raise SnapshotError("pull_requests must be an array")
    raw_incomplete = snapshot.get("incomplete_reasons", [])
    if not isinstance(raw_incomplete, list) or any(not isinstance(x, str) or not x for x in raw_incomplete):
        raise SnapshotError("incomplete_reasons must be an array of non-empty strings")
    incomplete = sorted(set(raw_incomplete))
    prs: list[dict[str, Any]] = []
    seen: set[int] = set()
    for raw in raw_prs:
        if not isinstance(raw, dict) or not _positive_int(raw.get("number")):
            raise SnapshotError("each PR requires a positive integer number")
        number = raw["number"]
        if number in seen:
            raise SnapshotError(f"duplicate PR number: {number}")
        seen.add(number)
        required = ("base_repo", "base_ref", "base_sha", "head_repo", "head_ref", "head_sha")
        if any(not isinstance(raw.get(k), str) or not raw[k] for k in required):
            raise SnapshotError(f"PR #{number} is missing an exact repo/ref/SHA identity")
        prs.append(dict(raw))
    prs.sort(key=lambda p: p["number"])
    parents, topology_findings = _topology(prs)
    topology_blocked = {f["pr"] for f in topology_findings if f.get("severity") == "blocked"}
    order, cycles = _topological_order([p["number"] for p in prs], parents)
    by_number = {p["number"]: p for p in prs}
    plans: dict[int, dict[str, Any]] = {}
    findings = list(topology_findings)

    for number in order:
        p = by_number[number]
        relationship = _relationship(p)
        reasons: list[str] = []
        if incomplete:
            reasons.append("snapshot inventory is incomplete")
        if number in topology_blocked:
            reasons.append("branch topology evidence is ambiguous or stale")
        if p.get("state") != "open":
            reasons.append("pull request state is not positively verified as open")
        if p.get("draft") is not False:
            reasons.append("PR draft state is not positively verified as ready")
        if p.get("head_repo") != p.get("base_repo"):
            reasons.append("fork-owned head branch is not eligible for automatic refresh")
        if p.get("head_ref_exists") is not True or p.get("base_ref_exists") is not True:
            reasons.append("base/head ref existence is not positively verified")
        if not p.get("head_sha") or not p.get("base_sha"):
            reasons.append("exact base/head SHA is unavailable")
        if p.get("comparison_consistent") is not True:
            reasons.append("comparison evidence does not match the requested SHAs")
        if p.get("protected") is not False:
            reasons.append("head branch protection state is not verified as unprotected")
        if p.get("mergeable_state") in ("dirty", "conflicting"):
            reasons.append("provider reports merge conflicts")
        if p.get("mergeable_state") not in ("clean", "behind"):
            reasons.append("provider mergeability is not confirmed clean or conflict-free behind")
        parent = parents.get(number)
        if parent is not None and parent in plans and plans[parent]["status"] not in ("already_current", "planned"):
            reasons.append(f"parent PR #{parent} is not safely refreshable")
        if relationship == "identical":
            status = "already_current" if not reasons else "blocked"
            operation = "none"
        elif relationship == "head_behind_base":
            status = "blocked" if reasons else "planned"
            operation = "refresh_pr_branch" if not reasons else "none"
        elif relationship == "base_behind_head":
            status = "already_current" if not reasons else "blocked"
            operation = "none"
        elif relationship == "diverged":
            status = "conflict_review" if not reasons else "blocked"
            operation = "manual_review" if not reasons else "none"
            reasons.append("base and head have diverged; automatic refresh is prohibited")
        else:
            status = "blocked"
            operation = "none"
            reasons.append("ancestry relationship is unknown")
        plan = {
            "pr": number,
            "parent_pr": parent,
            "base_repo": p["base_repo"],
            "base_ref": p["base_ref"],
            "base_sha": p["base_sha"],
            "head_repo": p["head_repo"],
            "head_ref": p["head_ref"],
            "head_sha": p["head_sha"],
            "relationship": relationship,
            "operation": operation,
            "strategy": "merge_update_only",
            "expected_head_sha": p["head_sha"],
            "expected_base_sha": p["base_sha"],
            "status": status,
            "reasons": sorted(set(reasons)),
            "execution": "not_authorized_read_only_plan",
        }
        plans[number] = plan
        if status in ("blocked", "conflict_review"):
            findings.append({
                "code": "branch_refresh_" + status,
                "pr": number,
                "severity": "blocked" if status == "blocked" else "warning",
                "message": "; ".join(plan["reasons"]) or "Manual review required.",
            })

    for number in cycles:
        plans[number] = {
            "pr": number, "parent_pr": parents.get(number), "operation": "none",
            "status": "blocked", "relationship": "unknown", "strategy": "none",
            "reasons": ["PR dependency cycle detected"], "execution": "not_authorized_read_only_plan",
        }
        findings.append({
            "code": "dependency_cycle", "pr": number, "severity": "blocked",
            "message": "PR belongs to or is downstream of a dependency cycle.",
        })

    ordered_plans = [plans[n] for n in order if n in plans]
    ordered_plans.extend(plans[n] for n in cycles if n in plans)
    status = "incomplete" if incomplete else (
        "blocked" if cycles or any(p["status"] == "blocked" for p in ordered_plans)
        else "review_required" if any(p["status"] == "conflict_review" for p in ordered_plans)
        else "planned"
    )
    return {
        "schema_version": 1,
        "engine": "agnostic-branch-synchronization",
        "repository": repository,
        "snapshot_id": snapshot.get("snapshot_id"),
        "observed_at": snapshot.get("observed_at"),
        "status": status,
        "read_only": True,
        "default_strategy": "merge_update_only",
        "force_push": False,
        "rebase": False,
        "pr_merge": False,
        "mirror_propagation": False,
        "incomplete_reasons": incomplete,
        "parent_first_order": order if not cycles and not incomplete else [],
        "plans": ordered_plans,
        "findings": sorted(findings, key=lambda f: (f.get("pr", 0), f["code"])),
        "execution": "none",
    }


def render_markdown(report: dict[str, Any]) -> str:
    lines = [
        f"# Branch synchronization plan — {report['repository']}", "",
        f"- Status: **{report['status']}**",
        f"- Snapshot: {report.get('snapshot_id') or 'unspecified'}",
        f"- Observed: {report.get('observed_at') or 'unknown'}",
        "- Mode: read-only; no provider writes or workflow dispatches",
        "- Strategy: merge-update only; no rebase, force-push, PR merge, or mirror propagation", "",
        "| PR | Relationship | Planned operation | Status | Expected head SHA |",
        "|---:|---|---|---|---|",
    ]
    for p in report["plans"]:
        lines.append(
            f"| #{p['pr']} | {p.get('relationship', 'unknown')} | {p.get('operation', 'none')} "
            f"| {p['status']} | {(p.get('expected_head_sha') or '—')[:12]} |"
        )
    lines += ["", "## Blockers and findings", ""]
    lines += [
        f"- PR #{f.get('pr', '—')}: **{f['code']}** — {f['message']}"
        for f in report["findings"]
    ] or ["- None."]
    lines += ["", "## Execution boundary", "",
              "This artifact is a plan only. It does not update branches, merge PRs, dispatch workflows, or write mirrors.", ""]
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", required=True, help="revision-pinned snapshot JSON")
    parser.add_argument("--format", choices=("json", "markdown"), default="json")
    args = parser.parse_args()
    try:
        snapshot = json.loads(Path(args.input).read_text(encoding="utf-8"))
        report = build_plan(snapshot)
    except (OSError, json.JSONDecodeError, SnapshotError) as exc:
        print(f"branch-sync-engine: {exc}", file=sys.stderr)
        return 2
    output = json.dumps(report, indent=2, sort_keys=True) + "\n" if args.format == "json" else render_markdown(report)
    sys.stdout.write(output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
