#!/usr/bin/env python3
"""Build a deterministic, offline, non-executable Git backport plan.

Input is a captured provider observation. This tool performs no network access,
Git operations, credential lookup, ref updates, pushes, or pull-request writes.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

COMMIT_RE = re.compile(r"^(?:[0-9a-f]{40}|[0-9a-f]{64})$", re.IGNORECASE)
COMMIT_PREFIX_RE = re.compile(r"^[0-9a-f]{7,64}$", re.IGNORECASE)
REPOSITORY_PART_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]*$")
COMMAND_RE = re.compile(
    r"^/backport(!)?(?:\s+(.*?))?\s+to\s+([A-Za-z0-9][A-Za-z0-9._/-]{0,99})$",
    re.IGNORECASE,
)
STANDARD_ASSOCIATIONS = {"OWNER", "MEMBER", "COLLABORATOR", "CONTRIBUTOR"}
IMMEDIATE_ASSOCIATIONS = {"OWNER", "MEMBER", "COLLABORATOR"}


class PlanError(ValueError):
    """Raised when a captured backport observation is invalid."""


def valid_commit(value: Any) -> bool:
    return isinstance(value, str) and COMMIT_RE.fullmatch(value) is not None


def valid_branch(value: Any) -> bool:
    if not isinstance(value, str) or not value or len(value) > 100:
        return False
    if value == "HEAD" or ".." in value or value.endswith("."):
        return False
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._/-]*", value):
        return False
    parts = value.split("/")
    return all(
        part not in ("", ".", "..")
        and not part.startswith(".")
        and not part.endswith(".lock")
        for part in parts
    ) and "@{" not in value


def parse_command(command: str) -> dict[str, Any]:
    if not isinstance(command, str):
        raise PlanError("command must be a string")
    first_line = command.strip().splitlines()[0] if command.strip() else ""
    match = COMMAND_RE.fullmatch(first_line.strip())
    if not match:
        raise PlanError("command must be '/backport [commit ...] to <branch>' or '/backport! [commit ...] to <branch>'")
    forced, commit_text, branch = match.groups()
    if not valid_branch(branch):
        raise PlanError("target branch is not a safe branch name")
    tokens = (commit_text or "").split()
    if any(not COMMIT_PREFIX_RE.fullmatch(token) for token in tokens):
        raise PlanError("each selected commit must be a hexadecimal Git commit ID/prefix of 7-64 characters")
    if len({token.lower() for token in tokens}) != len(tokens):
        raise PlanError("duplicate commit selectors are not allowed")
    return {"immediate": bool(forced), "selectors": tokens, "target_branch": branch}


def _block(blockers: list[str], message: str) -> None:
    if message not in blockers:
        blockers.append(message)


def build_plan(snapshot: Any) -> dict[str, Any]:
    if not isinstance(snapshot, dict):
        raise PlanError("snapshot must be a JSON object")
    if set(snapshot) != {"schema_version", "command", "repository", "source_pr", "actor", "target"}:
        raise PlanError("snapshot contains missing or unexpected top-level fields")
    if snapshot.get("schema_version") != "1.0":
        raise PlanError("schema_version must be '1.0'")
    repository = snapshot.get("repository")
    source_pr = snapshot.get("source_pr")
    actor = snapshot.get("actor")
    target = snapshot.get("target")
    for key, value in (("repository", repository), ("source_pr", source_pr), ("actor", actor), ("target", target)):
        if not isinstance(value, dict):
            raise PlanError(f"{key} must be an object")
    expected_fields = {
        "repository": {"owner", "name"},
        "source_pr": {"number", "state", "merged", "head_sha", "commits"},
        "actor": {"association"},
        "target": {"branch", "head_sha", "allowed_branches"},
    }
    for key, allowed in expected_fields.items():
        if set(snapshot[key]) != allowed:
            raise PlanError(f"{key} contains missing or unexpected fields")
    if not isinstance(snapshot.get("command"), str):
        raise PlanError("command must be a string")

    owner, name = repository.get("owner"), repository.get("name")
    if not all(isinstance(value, str) and REPOSITORY_PART_RE.fullmatch(value) for value in (owner, name)):
        raise PlanError("repository.owner and repository.name must be safe credential-free identifiers")
    pr_number = source_pr.get("number")
    if not isinstance(pr_number, int) or isinstance(pr_number, bool) or pr_number <= 0:
        raise PlanError("source_pr.number must be a positive integer")
    if source_pr.get("state") not in ("open", "closed") or not isinstance(source_pr.get("merged"), bool):
        raise PlanError("source_pr.state and source_pr.merged are invalid")
    source_head = source_pr.get("head_sha")
    if not valid_commit(source_head):
        raise PlanError("source_pr.head_sha must be an exact Git commit ID")
    commits = source_pr.get("commits")
    if not isinstance(commits, list) or not commits:
        raise PlanError("source_pr.commits must be a non-empty array")

    normalized_commits: list[dict[str, Any]] = []
    seen_shas: set[str] = set()
    for index, item in enumerate(commits):
        if not isinstance(item, dict) or set(item) != {"sha", "parents"} or not valid_commit(item.get("sha")):
            raise PlanError(f"source_pr.commits[{index}] must contain only an exact sha and parents array")
        sha = item["sha"]
        if sha.lower() in seen_shas:
            raise PlanError(f"duplicate source commit ID: {sha}")
        seen_shas.add(sha.lower())
        parents = item["parents"]
        if not isinstance(parents, list) or not all(valid_commit(parent) for parent in parents):
            raise PlanError(f"source_pr.commits[{index}].parents must contain exact Git commit IDs")
        normalized_commits.append({"sha": sha, "parents": parents})

    try:
        parsed = parse_command(snapshot.get("command", ""))
    except PlanError as exc:
        parsed = None
        parse_error = str(exc)
    else:
        parse_error = None

    blockers: list[str] = []
    warnings: list[str] = []
    if parse_error:
        _block(blockers, parse_error)
        requested_branch = None
        immediate = False
        selectors: list[str] = []
    else:
        requested_branch = parsed["target_branch"]
        immediate = parsed["immediate"]
        selectors = parsed["selectors"]

    target_branch = target.get("branch")
    target_head = target.get("head_sha")
    allowlist = target.get("allowed_branches")
    if not valid_branch(target_branch):
        _block(blockers, "target.branch is not a safe branch name")
    if not valid_commit(target_head):
        _block(blockers, "target.head_sha must be an exact observed Git commit ID")
    if not isinstance(allowlist, list) or not all(valid_branch(item) for item in allowlist):
        _block(blockers, "target.allowed_branches must be an explicit list of safe branch names")
        allowlist = []
    if requested_branch is not None and requested_branch != target_branch:
        _block(blockers, "command target branch does not match the observed target branch")
    if target_branch not in allowlist:
        _block(blockers, "target branch is not present in the explicit target allowlist")

    association = actor.get("association")
    if not isinstance(association, str) or association.upper() not in STANDARD_ASSOCIATIONS:
        _block(blockers, "requesting actor is not eligible under the source association policy")
    elif immediate and association.upper() not in IMMEDIATE_ASSOCIATIONS:
        _block(blockers, "immediate mode requires owner/member/collaborator association")

    merged = source_pr["merged"]
    state = source_pr["state"]
    if merged and state != "closed":
        _block(blockers, "merged source pull request must be in closed state")
    if not merged and state == "closed":
        _block(blockers, "source pull request is closed without being merged")
    if not merged and not immediate and state == "open":
        warnings.append("standard request waits for source pull request merge")
    if immediate and not merged:
        warnings.append("immediate mode is a policy request only; separate FSA authorization and policy approval remain mandatory")

    if normalized_commits[-1]["sha"].lower() != source_head.lower():
        _block(blockers, "observed source commit list does not end at the observed pull request head")

    non_merge = [item for item in normalized_commits if len(item["parents"]) <= 1]
    merge_commits = [item["sha"] for item in normalized_commits if len(item["parents"]) > 1]
    selected: list[str] = []
    if selectors:
        for selector in selectors:
            matches = [item["sha"] for item in non_merge if item["sha"].lower().startswith(selector.lower())]
            if len(matches) != 1:
                _block(blockers, f"commit selector {selector!r} does not resolve to exactly one listed non-merge source commit")
            elif matches[0] not in selected:
                selected.append(matches[0])
    else:
        selected = [item["sha"] for item in non_merge]
    if not selected:
        _block(blockers, "no eligible non-merge commits remain for backport")

    status = "blocked" if blockers else "plan_ready"
    if not blockers and not merged and not immediate and state == "open":
        status = "waiting_for_merge"
    elif not blockers and immediate and not merged:
        status = "requires_policy_approval"

    return {
        "schema_version": "1.0",
        "operation": "backport.plan",
        "status": status,
        "execution_enabled": False,
        "authorization_required": True,
        "network_accessed": False,
        "repository": {"owner": owner, "name": name},
        "source_pr": {"number": pr_number, "state": state, "merged": merged, "head_sha": source_head},
        "request": {"mode": "immediate" if immediate else "after-merge", "actor_association": association},
        "target": {"branch": target_branch, "expected_head_sha": target_head},
        "selected_commits": selected,
        "excluded_merge_commits": merge_commits,
        "patch_applicability": "not_evaluated_offline",
        "duplicate_check_required": True,
        "required_authorization": {
            "operation": "backport.execute",
            "repository": f"{owner}/{name}",
            "source_pr": pr_number,
            "source_commits": selected,
            "target_branch": target_branch,
            "expected_target_head_sha": target_head,
        },
        "conflict_policy": "stop_and_require_manual_resolution",
        "force_push": False,
        "blockers": sorted(blockers),
        "warnings": sorted(warnings),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", help="Captured backport observation JSON")
    parser.add_argument("--output", help="Optional report output path")
    args = parser.parse_args()
    try:
        snapshot = json.loads(Path(args.input).read_text(encoding="utf-8"))
        report = build_plan(snapshot)
    except (OSError, json.JSONDecodeError, PlanError) as exc:
        print(f"backport-plan: rejected: {exc}", file=sys.stderr)
        return 1
    rendered = json.dumps(report, indent=2, sort_keys=True) + "\n"
    if args.output:
        Path(args.output).write_text(rendered, encoding="utf-8")
    else:
        sys.stdout.write(rendered)
    return 0 if report["status"] != "blocked" else 2


if __name__ == "__main__":
    raise SystemExit(main())
