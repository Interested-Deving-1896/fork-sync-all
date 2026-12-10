#!/usr/bin/env python3
"""Create review-only GitHub candidate PRs from explicitly approved patch bundles.

Dry-run is the default. Live execution requires --live, GH_TOKEN, an explicit
repository allowlist, an immutable expected base SHA, and a complete patch.
This adapter never merges, force-pushes, or updates an existing branch.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import PurePosixPath
from typing import Any

API = "https://api.github.com"
SHA_RE = re.compile(r"^[0-9a-f]{40}$")


class AdapterError(ValueError):
    pass


def _safe_path(value: Any) -> str:
    if not isinstance(value, str) or not value or value.startswith(("/", "~")) or "\\" in value:
        raise AdapterError("patch path must be a relative POSIX repository path")
    parts = PurePosixPath(value).parts
    if any(part in {"", ".", ".."} for part in parts) or str(PurePosixPath(value)) != value:
        raise AdapterError("patch path is not canonical or escapes repository root")
    return value


def validate_inputs(config: Any, proposal: Any) -> dict[str, Any]:
    if not isinstance(config, dict) or config.get("schema_version") != 1:
        raise AdapterError("adapter config schema_version must be 1")
    targets = config.get("targets")
    if not isinstance(targets, dict) or not targets:
        raise AdapterError("config.targets must be a non-empty repository allowlist")
    if not isinstance(proposal, dict):
        raise AdapterError("proposal must be an object")
    change_id = proposal.get("change_id")
    if not isinstance(change_id, str) or not change_id.strip():
        raise AdapterError("change_id is required")
    plan = proposal.get("plan")
    if not isinstance(plan, dict) or plan.get("status") != "planned" or plan.get("operation") != "candidate_pull_request":
        raise AdapterError("only a planned candidate_pull_request may be executed")
    repo = proposal.get("repository")
    if repo not in targets:
        raise AdapterError("target repository is not in the explicit allowlist")
    target = targets[repo]
    if not isinstance(target, dict) or not isinstance(target.get("base_branch"), str) or not target["base_branch"]:
        raise AdapterError("allowlisted target requires base_branch")
    prefixes = target.get("allowed_path_prefixes")
    if not isinstance(prefixes, list) or not prefixes or not all(isinstance(x, str) and x for x in prefixes):
        raise AdapterError("allowlisted target requires allowed_path_prefixes")
    expected_base = proposal.get("expected_base_sha")
    if not isinstance(expected_base, str) or not SHA_RE.fullmatch(expected_base):
        raise AdapterError("expected_base_sha must be a full immutable 40-character commit SHA")
    evidence = proposal.get("evidence")
    if not isinstance(evidence, dict):
        raise AdapterError("evidence is required")
    if evidence.get("provenance_verified") is not True:
        raise AdapterError("provenance must be verified")
    if evidence.get("license_review") not in {"approved", "not_required"}:
        raise AdapterError("license review must be approved or not_required")
    if evidence.get("conflict") is not False:
        raise AdapterError("conflicts or unknown conflict state block execution")
    if evidence.get("security_sensitive") is True and evidence.get("security_review") != "approved":
        raise AdapterError("security-sensitive changes require restricted review approval")
    if evidence.get("target_validation") != "passed":
        raise AdapterError("target-specific validation must be passed")
    source_revision = proposal.get("source_revision")
    if not isinstance(source_revision, str) or not SHA_RE.fullmatch(source_revision):
        raise AdapterError("source_revision must be a full immutable commit SHA")
    files = proposal.get("files")
    if not isinstance(files, list) or not files:
        raise AdapterError("files must contain the complete non-empty patch bundle")
    normalized = []
    seen = set()
    for item in files:
        if not isinstance(item, dict) or item.get("operation") not in {"add", "modify"}:
            raise AdapterError("only explicit add/modify file entries are supported")
        path = _safe_path(item.get("path"))
        if path in seen:
            raise AdapterError("duplicate patch path: " + path)
        seen.add(path)
        if not any(path == p.rstrip("/") or path.startswith(p.rstrip("/") + "/") for p in prefixes):
            raise AdapterError("patch path is outside target allowlist: " + path)
        if not isinstance(item.get("content"), str):
            raise AdapterError("patch file content must be UTF-8 text")
        normalized.append({"path": path, "operation": item["operation"], "content": item["content"]})
    evidence_paths = evidence.get("paths")
    if not isinstance(evidence_paths, list) or sorted(set(_safe_path(p) for p in evidence_paths)) != sorted(seen):
        raise AdapterError("patch paths must exactly match the reviewed evidence path set")
    return {
        "change_id": change_id.strip(),
        "repository": repo,
        "target": target,
        "expected_base_sha": expected_base,
        "source_revision": source_revision,
        "evidence": evidence,
        "files": sorted(normalized, key=lambda x: x["path"]),
    }


class GitHubAPI:
    def __init__(self, token: str):
        self.token = token

    def request(self, method: str, path: str, payload: dict[str, Any] | None = None) -> Any:
        data = None if payload is None else json.dumps(payload).encode("utf-8")
        req = urllib.request.Request(
            API + path,
            data=data,
            method=method,
            headers={
                "Authorization": "Bearer " + self.token,
                "Accept": "application/vnd.github+json",
                "X-GitHub-Api-Version": "2022-11-28",
                "Content-Type": "application/json",
                "User-Agent": "FSA-Shared-Overlay-Adapter",
            },
        )
        try:
            with urllib.request.urlopen(req, timeout=30) as response:
                raw = response.read()
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", "replace")
            raise AdapterError(f"GitHub API {method} {path} returned HTTP {exc.code}: {detail[:1000]}") from exc
        except (urllib.error.URLError, TimeoutError) as exc:
            raise AdapterError(f"GitHub API transport failure: {exc}") from exc
        return json.loads(raw) if raw else {}


def _branch_name(change_id: str) -> str:
    digest = hashlib.sha256(change_id.encode("utf-8")).hexdigest()[:16]
    return "fsa/shared-overlay/" + digest


def execute_proposal(config: Any, proposal: Any, api: Any = None, live: bool = False) -> dict[str, Any]:
    item = validate_inputs(config, proposal)
    branch = _branch_name(item["change_id"])
    repo = item["repository"]
    base = item["target"]["base_branch"]
    summary = {
        "schema_version": 1,
        "status": "dry_run" if not live else "ready",
        "repository": repo,
        "base_branch": base,
        "branch": branch,
        "change_id": item["change_id"],
        "source_revision": item["source_revision"],
        "expected_base_sha": item["expected_base_sha"],
        "paths": [f["path"] for f in item["files"]],
        "execution": "none",
        "auto_merge": False,
        "force_push": False,
    }
    if not live:
        return summary
    if api is None:
        raise AdapterError("live execution requires an authenticated API client")
    owner, name = repo.split("/", 1)
    prefix = f"/repos/{owner}/{name}"
    head = urllib.parse.quote(f"{owner}:{branch}", safe="")
    base_q = urllib.parse.quote(base, safe="")
    existing = api.request("GET", f"{prefix}/pulls?state=all&head={head}&base={base_q}")
    if existing:
        pr = existing[0]
        return {**summary, "status": "already_proposed", "execution": "existing_pr", "pull_request": pr.get("html_url"), "pull_request_number": pr.get("number")}
    try:
        api.request("GET", f"{prefix}/git/ref/heads/{urllib.parse.quote(branch, safe='/')}")
    except AdapterError as exc:
        if "HTTP 404" not in str(exc):
            raise
    else:
        raise AdapterError("deterministic branch already exists without a matching PR; refusing to adopt or overwrite it")
    base_ref = api.request("GET", f"{prefix}/git/ref/heads/{urllib.parse.quote(base, safe='/')}")
    base_sha = base_ref.get("object", {}).get("sha")
    if base_sha != item["expected_base_sha"]:
        raise AdapterError("target base moved since validation; refresh evidence and re-plan")
    base_commit = api.request("GET", f"{prefix}/git/commits/{base_sha}")
    tree_entries = []
    for file in item["files"]:
        blob = api.request("POST", f"{prefix}/git/blobs", {"content": file["content"], "encoding": "utf-8"})
        tree_entries.append({"path": file["path"], "mode": "100644", "type": "blob", "sha": blob["sha"]})
    tree = api.request("POST", f"{prefix}/git/trees", {"base_tree": base_commit["tree"]["sha"], "tree": tree_entries})
    commit = api.request("POST", f"{prefix}/git/commits", {
        "message": f"chore(shared-overlay): propose {item['change_id']}",
        "tree": tree["sha"],
        "parents": [base_sha],
    })
    api.request("POST", f"{prefix}/git/refs", {"ref": "refs/heads/" + branch, "sha": commit["sha"]})
    title = f"chore(shared-overlay): {item['change_id']}"
    body = (
        "## Shared Overlay candidate\n\n"
        f"- Stable change ID: `{item['change_id']}`\n"
        f"- Source revision: `{item['source_revision']}`\n"
        f"- Target base revision: `{base_sha}`\n"
        f"- Evidence: provenance verified; license review {item['evidence']['license_review']}; "
        "conflict-free; target validation passed.\n\n"
        "This is a review-only candidate generated by FSA. It is not auto-merged. "
        "Review the diff, policy, provenance, licensing, and target checks before promotion."
    )
    pr = api.request("POST", f"{prefix}/pulls", {"title": title, "head": branch, "base": base, "body": body, "maintainer_can_modify": False})
    return {**summary, "status": "created", "execution": "candidate_pr_created", "pull_request": pr.get("html_url"), "pull_request_number": pr.get("number"), "commit_sha": commit["sha"]}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", required=True)
    parser.add_argument("--proposal", required=True)
    parser.add_argument("--live", action="store_true", help="perform GitHub writes; omitted means dry-run")
    args = parser.parse_args()
    try:
        with open(args.config, encoding="utf-8") as stream:
            config = json.load(stream)
        with open(args.proposal, encoding="utf-8") as stream:
            proposal = json.load(stream)
        api = None
        if args.live:
            token = os.environ.get("GH_TOKEN")
            if not token:
                raise AdapterError("GH_TOKEN is required for --live")
            api = GitHubAPI(token)
        result = execute_proposal(config, proposal, api=api, live=args.live)
    except (OSError, json.JSONDecodeError, AdapterError) as exc:
        print(json.dumps({"status": "blocked", "error": str(exc)}, indent=2))
        return 2
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
