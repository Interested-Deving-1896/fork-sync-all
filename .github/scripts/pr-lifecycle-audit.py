#!/usr/bin/env python3
"""Read-only audit of open PR lifecycle state for GitHub Actions.

Reports evidence from the current PR head SHA. It deliberately does not merge,
change draft state, update branches, or write comments.
"""
from __future__ import annotations

import json
import os
import sys
import urllib.error
import urllib.request
from typing import Any

API = os.environ.get("GITHUB_API_URL", "https://api.github.com").rstrip("/")
REPO = os.environ.get("GITHUB_REPOSITORY", "")
TOKEN = os.environ.get("GITHUB_TOKEN", "")


class ApiError(RuntimeError):
    pass


def api_get(path: str) -> dict[str, Any]:
    request = urllib.request.Request(
        API + path,
        headers={
            "Accept": "application/vnd.github+json",
            "Authorization": f"Bearer {TOKEN}",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "fork-sync-all-pr-lifecycle-auditor",
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=20) as response:
            return json.loads(response.read().decode("utf-8"))
    except (urllib.error.URLError, urllib.error.HTTPError, TimeoutError, json.JSONDecodeError) as exc:
        raise ApiError(f"GitHub API request failed for {path}: {exc}") from exc


def paginated(path: str, key: str) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    page = 1
    while True:
        separator = "&" if "?" in path else "?"
        payload = api_get(f"{path}{separator}per_page=100&page={page}")
        # Accept bare-list or keyed-list responses only; fail closed on malformed data.
        if isinstance(payload, list):
            batch = payload
        elif isinstance(payload, dict) and key in payload and isinstance(payload[key], list):
            batch = payload[key]
        else:
            raise ApiError(
                f"Unexpected API response for {path}: expected a list or an object "
                f"containing a {key} list"
            )
        items.extend(batch)
        if len(batch) < 100:
            return items
        page += 1


def legacy_status_checks(statuses: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Normalize the newest legacy commit status per context to check-run shape."""
    latest_by_context: dict[str, dict[str, Any]] = {}
    for item in statuses:
        context = str(item.get("context") or "legacy commit status")
        current = latest_by_context.get(context)
        created_at = str(item.get("created_at") or "")
        current_created_at = str((current or {}).get("created_at") or "")
        if current is None or created_at > current_created_at:
            latest_by_context[context] = item

    normalized: list[dict[str, Any]] = []
    for context, item in latest_by_context.items():
        state = str(item.get("state", "unknown")).lower()
        if state == "pending":
            status, conclusion = "in_progress", None
        elif state == "success":
            status, conclusion = "completed", "success"
        elif state in {"failure", "error"}:
            status, conclusion = "completed", "failure"
        else:
            status, conclusion = "completed", "unknown"
        normalized.append({"name": context, "status": status, "conclusion": conclusion})
    return normalized


def check_state(checks: list[dict[str, Any]]) -> str:
    if not checks:
        return "unknown"
    active = [c for c in checks if c.get("status") != "completed"]
    if active:
        return "running"
    conclusions = [str(c.get("conclusion") or "unknown") for c in checks]
    if any(x in {"failure", "timed_out", "action_required", "startup_failure"} for x in conclusions):
        return "failed"
    if any(x in {"cancelled", "stale", "unknown", "neutral"} for x in conclusions):
        return "investigate"
    if all(x in {"success", "skipped"} for x in conclusions):
        return "completed"
    return "investigate"




def compare_evidence(pr: dict[str, Any]) -> tuple[str, str]:
    """Verify freshness against the PR's exact base/head SHAs using a complete compare inventory."""
    base = (pr.get("base") or {}).get("sha")
    head = (pr.get("head") or {}).get("sha")
    valid_sha = lambda value: isinstance(value, str) and len(value) == 40 and all(c in "0123456789abcdefABCDEF" for c in value)
    if not valid_sha(base) or not valid_sha(head):
        return "UNKNOWN", "PR base/head SHA is missing or malformed; freshness cannot be established."

    commits: list[dict[str, Any]] = []
    page = 1
    metadata: dict[str, Any] | None = None
    while True:
        payload = api_get(f"/repos/{REPO}/compare/{base}...{head}?per_page=100&page={page}")
        if not isinstance(payload, dict):
            return "UNKNOWN", "Compare API returned a non-object response."
        if metadata is None:
            metadata = payload
        batch = payload.get("commits")
        if not isinstance(batch, list):
            return "UNKNOWN", "Compare response has no complete commit-list field."
        commits.extend(batch)
        if len(batch) < 100:
            break
        page += 1
        if page > 100:
            return "UNKNOWN", "Compare pagination exceeded the safety bound."

    assert metadata is not None
    total = metadata.get("total_commits")
    ahead = metadata.get("ahead_by")
    behind = metadata.get("behind_by")
    status = metadata.get("status")
    base_commit = (metadata.get("base_commit") or {}).get("sha")
    head_commit = (metadata.get("head_commit") or {}).get("sha")
    merge_base = (metadata.get("merge_base_commit") or {}).get("sha")
    if any(not isinstance(n, int) or n < 0 for n in (total, ahead, behind)):
        return "UNKNOWN", "Compare counts are missing or malformed."
    if base_commit != base or head_commit != head:
        return "UNKNOWN", "Compare response does not match the pinned PR base/head SHAs."
    if not valid_sha(merge_base):
        return "MANUAL REVIEW", "No verified merge base is available for this PR."
    if total != ahead or len(commits) != total:
        return "UNKNOWN", f"Compare commit inventory is incomplete or inconsistent (total={total}, ahead={ahead}, returned={len(commits)})."
    if status == "behind" and behind > 0 and ahead == 0:
        return "STALE", f"PR head is behind its base by {behind} commit(s)."
    if status == "diverged" and behind > 0 and ahead > 0:
        return "MANUAL REVIEW", f"PR and base have diverged (ahead={ahead}, behind={behind}); reconcile separately."
    if status == "ahead" and ahead > 0 and behind == 0:
        return "CURRENT", f"Exact compare confirms the PR is {ahead} commit(s) ahead and not behind."
    if status == "identical" and ahead == 0 and behind == 0 and total == 0:
        return "CURRENT", "Exact compare confirms PR head and base are identical."
    return "UNKNOWN", f"Compare status/count combination is inconsistent or unsupported: {status!r}."


def classify(pr: dict[str, Any], checks: list[dict[str, Any]], freshness: tuple[str, str] = ("UNKNOWN", "Freshness evidence was not supplied.")) -> tuple[str, str]:
    # A known merge conflict is actionable even while checks are still running.
    merge_state = str(pr.get("mergeable_state") or "").lower()
    if pr.get("mergeable") is False or merge_state in {"dirty", "conflicting"}:
        return "BLOCKED", "GitHub reports merge conflicts; resolve them before review can finish."
    if merge_state in {"blocked", "unstable"}:
        return "BLOCKED", f"GitHub mergeable state is {merge_state}; inspect required checks and branch rules."
    freshness_state, freshness_reason = freshness
    if freshness_state != "CURRENT":
        return freshness_state, freshness_reason

    state = check_state(checks)
    if state == "running":
        return "RUNNING", "One or more checks for the current head are queued or in progress."
    if state == "failed":
        return "BLOCKED", "At least one visible check for the current head failed or requires action."
    if state == "investigate":
        return "INVESTIGATE", "A check was cancelled, neutral, stale, or inconclusive."
    if state == "unknown":
        return "UNKNOWN", "No check runs are visible for the current head SHA."
    if pr.get("draft"):
        return "DRAFT — REVIEW STATE NOT SET", "Visible checks completed, but the PR remains a draft; a human must decide whether it is ready for review."
    return "REVIEW REQUIRED", "Visible checks completed; verify required checks, approvals, and branch rules in GitHub."


def audit() -> str:
    if not REPO or not TOKEN:
        raise ApiError("GITHUB_REPOSITORY and GITHUB_TOKEN are required.")
    pulls = paginated(f"/repos/{REPO}/pulls?state=open", "items")
    if not pulls:
        pulls = []
    rows: list[tuple[int, str, str, str]] = []
    counts: dict[str, int] = {}
    for pr in pulls:
        number = pr.get("number")
        head = (pr.get("head") or {}).get("sha", "")
        title = str(pr.get("title", f"PR #{number}")).replace("|", "\\|").replace("\n", " ")
        url = pr.get("html_url", f"https://github.com/{REPO}/pull/{number}")
        if not number or not head:
            status, reason = "UNKNOWN", "Missing PR number or head SHA."
        else:
            try:
                # Check-runs can exceed the API default page size; inspect every page
                # so a later failed or active check cannot be silently missed.
                checks = paginated(f"/repos/{REPO}/commits/{head}/check-runs", "check_runs")
                # Legacy commit statuses are separate from the Check Runs API.
                statuses = paginated(f"/repos/{REPO}/commits/{head}/statuses", "statuses")
                checks.extend(legacy_status_checks(statuses))
                freshness = compare_evidence(pr)
                status, reason = classify(pr, checks, freshness)
            except ApiError as exc:
                status, reason = "UNKNOWN", str(exc)
        counts[status] = counts.get(status, 0) + 1
        rows.append((number, f"[#{number} {title}]({url})", status, reason))

    lines = [
        "# Fork-Sync-All PR Lifecycle Audit",
        "",
        f"- Repository: `{REPO}`",
        f"- Open PRs inspected: **{len(rows)}**",
        "- Mode: **read-only** — no merges, branch updates, draft changes, or comments.",
        "- Scope note: check runs are evaluated against each PR's current head SHA.",
        "- A completed set of visible checks is not, by itself, proof that branch protection or approvals are satisfied.",
        "",
        "## Summary",
        "",
    ]
    lines.extend(f"- **{name}:** {count}" for name, count in sorted(counts.items()))
    lines += ["", "## Pull requests", "", "| PR | Status | Evidence / next action |", "|---|---|---|"]
    for _, link, status, reason in rows:
        safe_reason = reason.replace("|", "\\|")
        lines.append(f"| {link} | **{status}** | {safe_reason} |")
    if not rows:
        lines.append("| — | — | No open pull requests found. |")
    lines += ["", "## Interpretation", "",
              "- **RUNNING** means at least one current-head check is not completed.",
              "- **BLOCKED** means a failing check or a reported merge blocker was found.",
              "- **DRAFT — REVIEW STATE NOT SET** means visible checks completed but the PR remains a draft; this auditor will not promote it.",
              "- **REVIEW REQUIRED** is deliberately not labelled merge-ready: required checks, approvals, and repository rules must still be verified.",
              "- **UNKNOWN / INVESTIGATE** means the auditor could not safely infer completion."]
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    try:
        report = audit()
        summary_path = os.environ.get("GITHUB_STEP_SUMMARY")
        if summary_path:
            with open(summary_path, "a", encoding="utf-8") as summary:
                summary.write(report)
        print(report)
    except ApiError as exc:
        print(f"PR lifecycle audit incomplete: {exc}", file=sys.stderr)
        sys.exit(2)
