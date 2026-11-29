#!/usr/bin/env python3
"""Read-only normalizers for GitHub Pull Requests and GitLab Merge Requests.

The adapters consume provider API response JSON supplied by a caller. They do
not perform network requests, resolve credentials, or mutate either provider.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any
from urllib.parse import urlparse


class AdapterError(ValueError):
    """Raised when provider data is incomplete or ambiguous."""


def _required(value: Any, field: str) -> Any:
    if value is None or value == "":
        raise AdapterError(f"missing required provider field: {field}")
    return value


def _mapping(value: Any, field: str) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise AdapterError(f"{field} must be an object")
    return value


def _repo_parts(full_name: str, field: str) -> tuple[str, str]:
    parts = _required(full_name, field).split("/")
    if len(parts) != 2 or not all(parts):
        raise AdapterError(f"{field} must be an exact namespace/repository pair")
    return parts[0], parts[1]


def _host(url: str, field: str) -> str:
    parsed = urlparse(_required(url, field))
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        raise AdapterError(f"{field} must be an absolute HTTP(S) URL")
    return f"{parsed.scheme}://{parsed.netloc}"


def _names(values: Any, field: str) -> list[str]:
    if values is None:
        return []
    if not isinstance(values, list):
        raise AdapterError(f"{field} must be a list")
    result = []
    for item in values:
        if isinstance(item, str):
            name = item
        elif isinstance(item, dict):
            name = item.get("login") or item.get("username") or item.get("name") or item.get("slug")
        else:
            name = None
        if not isinstance(name, str) or not name.strip():
            raise AdapterError(f"{field} contains an item without a stable name")
        result.append(name)
    return sorted(set(result), key=str.casefold)


def _state(value: Any) -> str:
    if value == "opened":
        return "open"
    if value not in {"open", "closed", "merged"}:
        raise AdapterError(f"unsupported or unknown provider lifecycle state: {value!r}")
    return value


def normalize_github_pr(raw: dict[str, Any]) -> dict[str, Any]:
    """Normalize a GitHub PR API response without guessing its repository."""
    pr = _mapping(raw, "github_pr")
    head = _mapping(pr.get("head"), "github_pr.head")
    base = _mapping(pr.get("base"), "github_pr.base")
    base_repo = _mapping(base.get("repo"), "github_pr.base.repo")
    head_repo = pr.get("head", {}).get("repo") or {}
    head_repo = _mapping(head_repo, "github_pr.head.repo") if head_repo else {}

    url = _required(pr.get("html_url"), "html_url")
    host = _host(url, "html_url")
    full_name = base_repo.get("full_name")
    namespace, repository = _repo_parts(full_name, "base.repo.full_name")
    head_full_name = head_repo.get("full_name")
    if head_full_name:
        _repo_parts(head_full_name, "head.repo.full_name")

    merged = pr.get("merged") is True or bool(pr.get("merged_at"))
    state = "merged" if merged else _state(pr.get("state"))
    head_sha = _required(head.get("sha"), "head.sha")
    if not re.fullmatch(r"[0-9a-fA-F]{7,64}", str(head_sha)):
        raise AdapterError("head.sha must be a hexadecimal commit SHA")

    milestone = pr.get("milestone")
    if isinstance(milestone, dict):
        milestone = milestone.get("title")

    return {
        "platform": "github",
        "host": host,
        "namespace": namespace,
        "repository": repository,
        "object_number": int(_required(pr.get("number"), "number")),
        "url": url,
        "title": str(_required(pr.get("title"), "title")),
        "description": pr.get("body") or "",
        "state": state,
        "draft": pr.get("draft") is True,
        "source_branch": str(_required(head.get("ref"), "head.ref")),
        "target_branch": str(_required(base.get("ref"), "base.ref")),
        "source_repository": head_full_name,
        "target_repository": full_name,
        "head_sha": str(head_sha),
        "base_sha": base.get("sha"),
        "labels": _names(pr.get("labels"), "labels"),
        "assignees": _names(pr.get("assignees"), "assignees"),
        "reviewers": _names(pr.get("requested_reviewers"), "requested_reviewers"),
        "milestone": milestone,
        "extensions": {
            "github": {
                "merged_at": pr.get("merged_at"),
                "merge_commit_sha": pr.get("merge_commit_sha"),
                "head_repo_id": head_repo.get("id"),
                "base_repo_id": base_repo.get("id"),
                "requested_team_reviewers": _names(
                    pr.get("requested_teams"), "requested_teams"
                ) if pr.get("requested_teams") is not None else [],
            }
        },
    }


def normalize_gitlab_mr(raw: dict[str, Any]) -> dict[str, Any]:
    """Normalize a GitLab MR API response; project identity must be explicit."""
    mr = _mapping(raw, "gitlab_mr")
    url = _required(mr.get("web_url"), "web_url")
    host = _host(url, "web_url")
    project_path = mr.get("project_path") or mr.get("references", {}).get("full")
    if project_path and "!" in project_path:
        project_path = project_path.rsplit("!", 1)[0]
    if not project_path:
        parsed_path = urlparse(url).path
        marker = "/-/merge_requests/"
        if marker not in parsed_path:
            raise AdapterError("cannot establish GitLab project path from web_url")
        project_path = parsed_path.split(marker, 1)[0].strip("/")
    parts = str(project_path).split("/")
    if len(parts) < 2 or not all(parts):
        raise AdapterError("GitLab project path must include namespace and project")
    namespace, repository = "/".join(parts[:-1]), parts[-1]

    diff_refs = mr.get("diff_refs") or {}
    head_sha = mr.get("sha") or diff_refs.get("head_sha")
    head_sha = _required(head_sha, "sha or diff_refs.head_sha")
    if not re.fullmatch(r"[0-9a-fA-F]{7,64}", str(head_sha)):
        raise AdapterError("GitLab head SHA must be a hexadecimal commit SHA")

    state = _state(mr.get("state"))
    draft = mr.get("draft") is True or mr.get("work_in_progress") is True
    if not draft and isinstance(mr.get("title"), str):
        draft = bool(re.match(r"^(draft|wip)(:|\s)", mr["title"], re.I))

    milestone = mr.get("milestone")
    if isinstance(milestone, dict):
        milestone = milestone.get("title")

    return {
        "platform": "gitlab",
        "host": host,
        "namespace": namespace,
        "repository": repository,
        "project_id": mr.get("target_project_id") or mr.get("project_id"),
        "object_number": int(_required(mr.get("iid"), "iid")),
        "url": url,
        "title": str(_required(mr.get("title"), "title")),
        "description": mr.get("description") or "",
        "state": state,
        "draft": draft,
        "source_branch": str(_required(mr.get("source_branch"), "source_branch")),
        "target_branch": str(_required(mr.get("target_branch"), "target_branch")),
        "source_repository": mr.get("source_project_path"),
        "target_repository": project_path,
        "head_sha": str(head_sha),
        "base_sha": diff_refs.get("base_sha"),
        "labels": _names(mr.get("labels"), "labels"),
        "assignees": _names(mr.get("assignees"), "assignees"),
        "reviewers": _names(mr.get("reviewers"), "reviewers"),
        "milestone": milestone,
        "extensions": {
            "gitlab": {
                "merged_at": mr.get("merged_at"),
                "merge_commit_sha": mr.get("merge_commit_sha"),
                "merge_status": mr.get("merge_status"),
                "detailed_merge_status": mr.get("detailed_merge_status"),
                "source_project_id": mr.get("source_project_id"),
                "target_project_id": mr.get("target_project_id"),
            }
        },
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--provider", choices=("github", "gitlab"), required=True)
    parser.add_argument("--input", type=Path, required=True)
    args = parser.parse_args()
    try:
        raw = json.loads(args.input.read_text(encoding="utf-8"))
        if not isinstance(raw, dict):
            raise AdapterError("provider response must be a JSON object")
        normalized = (
            normalize_github_pr(raw) if args.provider == "github"
            else normalize_gitlab_mr(raw)
        )
    except (OSError, json.JSONDecodeError, AdapterError, TypeError, ValueError) as exc:
        print(json.dumps({"ok": False, "error": str(exc)}, sort_keys=True), file=sys.stderr)
        return 2
    print(json.dumps(normalized, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
