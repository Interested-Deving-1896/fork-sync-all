#!/usr/bin/env python3
"""Read-only GitHub REST collector for Agnostic Main Tree snapshots.

The collector never clones, checks out, executes repository content, or writes to
GitHub. It resolves repository metadata and an immutable commit/tree, then reads
Git tree objects. Set GITHUB_TOKEN or GH_TOKEN for private repositories/rate
limits; credentials are sent only to api.github.com and are never serialized.
"""
from __future__ import annotations

import argparse
import base64
import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from typing import Any, Callable

API = "https://api.github.com"
SHA_RE = re.compile(r"^[0-9a-f]{40,64}$")
LFS_PREFIX = b"version https://git-lfs.github.com/spec/v1\n"


class GitHubAPIError(RuntimeError):
    pass


class GitHubClient:
    def __init__(self, token: str | None = None, opener: Callable = urllib.request.urlopen):
        self.token = token
        self.opener = opener

    def get(self, path: str) -> dict[str, Any]:
        url = API + path
        headers = {
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "fsa-agnostic-main-tree-readonly/1.0",
        }
        if self.token:
            headers["Authorization"] = "Bearer " + self.token
        request = urllib.request.Request(url, headers=headers, method="GET")
        try:
            with self.opener(request, timeout=30) as response:
                payload = response.read()
        except urllib.error.HTTPError as exc:
            # Never include request headers or credentials in error messages.
            detail = exc.read(512).decode("utf-8", "replace")
            raise GitHubAPIError(f"GitHub API GET failed ({exc.code}): {detail}") from None
        except (urllib.error.URLError, TimeoutError) as exc:
            raise GitHubAPIError(f"GitHub API GET unavailable: {type(exc).__name__}") from None
        try:
            value = json.loads(payload)
        except (UnicodeDecodeError, json.JSONDecodeError):
            raise GitHubAPIError("GitHub API returned a non-JSON response") from None
        if not isinstance(value, dict):
            raise GitHubAPIError("GitHub API response must be a JSON object")
        return value


class MainTreeGitHubCollector:
    def __init__(self, client: GitHubClient, max_tree_requests: int = 10000):
        if isinstance(max_tree_requests, bool) or max_tree_requests < 1:
            raise ValueError("max_tree_requests must be a positive integer")
        self.client = client
        self.max_tree_requests = max_tree_requests
        self.tree_requests = 0

    def _tree(self, sha: str, recursive: bool = False) -> dict[str, Any]:
        self.tree_requests += 1
        if self.tree_requests > self.max_tree_requests:
            raise GitHubAPIError("tree request budget exhausted")
        suffix = "?recursive=1" if recursive else ""
        return self.client.get(f"/repos/{self.repository}/git/trees/{sha}{suffix}")

    def collect(self, repository: str, ref: str | None = None, detect_lfs: bool = False) -> dict[str, Any]:
        if not isinstance(repository, str) or not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", repository):
            raise ValueError("repository must be owner/name")
        self.repository = repository
        metadata = self.client.get("/repos/" + repository)
        default_branch = metadata.get("default_branch")
        repo_id = metadata.get("id")
        if not isinstance(default_branch, str) or not default_branch or repo_id is None:
            raise GitHubAPIError("repository metadata lacks stable id/default_branch")
        selected_ref = ref or default_branch
        if not isinstance(selected_ref, str) or not selected_ref:
            raise ValueError("ref must be a non-empty string")
        commit = self.client.get("/repos/" + repository + "/commits/" + urllib.parse.quote(selected_ref, safe=""))
        commit_sha = commit.get("sha")
        tree = commit.get("commit", {}).get("tree", {})
        root_tree_sha = tree.get("sha") if isinstance(tree, dict) else None
        if not isinstance(commit_sha, str) or not SHA_RE.fullmatch(commit_sha):
            raise GitHubAPIError("resolved commit did not contain a valid immutable SHA")
        if not isinstance(root_tree_sha, str) or not SHA_RE.fullmatch(root_tree_sha):
            raise GitHubAPIError("resolved commit did not contain a valid root tree SHA")

        first = self._tree(root_tree_sha, recursive=True)
        raw_entries = first.get("tree")
        if not isinstance(raw_entries, list):
            raise GitHubAPIError("GitHub tree response lacks tree entries")
        unavailable: list[str] = []
        if first.get("truncated") is True:
            # Recursive responses are capped by GitHub. Walk each tree object
            # separately so a large repository is not silently marked complete.
            raw_entries = []
            pending = [(root_tree_sha, "")]
            seen_trees: set[str] = set()
            while pending:
                tree_sha, prefix = pending.pop()
                if tree_sha in seen_trees:
                    unavailable.append(prefix or "<root-tree-cycle>")
                    continue
                seen_trees.add(tree_sha)
                try:
                    page = self._tree(tree_sha, recursive=False)
                except GitHubAPIError:
                    unavailable.append(prefix or f"<tree:{tree_sha}>")
                    continue
                children = page.get("tree")
                if not isinstance(children, list) or page.get("truncated") is True:
                    unavailable.append(prefix or f"<tree:{tree_sha}>")
                    continue
                for child in children:
                    if not isinstance(child, dict) or not isinstance(child.get("path"), str):
                        unavailable.append(prefix or f"<tree:{tree_sha}>")
                        continue
                    path = prefix + child["path"]
                    entry = dict(child)
                    entry["path"] = path
                    raw_entries.append(entry)
                    if child.get("type") == "tree" and child.get("mode") == "040000":
                        child_sha = child.get("sha")
                        if isinstance(child_sha, str) and SHA_RE.fullmatch(child_sha):
                            pending.append((child_sha, path + "/"))
                        else:
                            unavailable.append(path)

        entries: list[dict[str, Any]] = []
        for item in raw_entries:
            if not isinstance(item, dict):
                unavailable.append("<malformed-tree-entry>")
                continue
            path, mode, object_type, sha = (item.get("path"), item.get("mode"), item.get("type"), item.get("sha"))
            if not isinstance(path, str) or not path or not isinstance(mode, str) or not isinstance(object_type, str) or not isinstance(sha, str) or not SHA_RE.fullmatch(sha):
                unavailable.append(path if isinstance(path, str) and path else "<malformed-tree-entry>")
                continue
            entry: dict[str, Any] = {
                "path": path,
                "mode": mode,
                "type": object_type,
                "sha": sha,
                "ownership": {"classifications": [{"class": "unknown", "evidence": [], "confidence": "unknown"}]},
            }
            size = item.get("size")
            if isinstance(size, int) and not isinstance(size, bool) and size >= 0:
                entry["size"] = size
            if detect_lfs and mode in ("100644", "100755") and object_type == "blob" and isinstance(size, int) and 0 <= size <= 1024:
                try:
                    blob = self.client.get(f"/repos/{repository}/git/blobs/{sha}")
                    if blob.get("encoding") == "base64" and isinstance(blob.get("content"), str):
                        content = base64.b64decode(blob["content"], validate=False)
                        entry["lfs_pointer"] = content.startswith(LFS_PREFIX)
                except (GitHubAPIError, ValueError):
                    unavailable.append(path + " (LFS pointer inspection unavailable)")
            entries.append(entry)

        entries.sort(key=lambda value: value["path"])
        unavailable = sorted(set(unavailable))
        complete = not unavailable
        return {
            "schema_version": "1.1.0",
            "provider": "github",
            "repository": {
                "id": str(repo_id),
                "full_name": repository,
                "default_branch": default_branch,
            },
            "ref": selected_ref,
            "commit_sha": commit_sha,
            "tree_sha": root_tree_sha,
            "observed_at": datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z"),
            "coverage": {
                "complete": complete,
                "scanned_entries": len(entries),
                "unavailable_paths": unavailable,
            },
            "entries": entries,
            "exclusions": [],
            "provenance": [
                f"GitHub REST repository metadata: {repository}",
                f"GitHub REST commit resolution: {selected_ref} -> {commit_sha}",
                f"GitHub Git Trees API root tree: {root_tree_sha}",
                "Ownership is intentionally unknown; no repository-name inference was performed.",
                "Submodules are recorded as gitlink entries; no submodule was initialized or fetched.",
                "LFS pointer detection is only performed when --detect-lfs is explicitly enabled.",
            ],
        }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("repository", help="GitHub owner/name")
    parser.add_argument("--ref", help="explicit branch, tag or commit; defaults to repository metadata default_branch")
    parser.add_argument("--output", default="-", help="output JSON path, or - for stdout")
    parser.add_argument("--detect-lfs", action="store_true", help="inspect only blobs <= 1 KiB for LFS pointer signatures")
    parser.add_argument("--max-tree-requests", type=int, default=10000)
    args = parser.parse_args()
    token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    try:
        collector = MainTreeGitHubCollector(GitHubClient(token), args.max_tree_requests)
        snapshot = collector.collect(args.repository, args.ref, args.detect_lfs)
        # The shared offline validator remains the schema/semantic authority.
        output = json.dumps(snapshot, sort_keys=True, indent=2) + "\n"
        if args.output == "-":
            sys.stdout.write(output)
        else:
            with open(args.output, "w", encoding="utf-8") as stream:
                stream.write(output)
        return 0 if snapshot["coverage"]["complete"] else 2
    except (GitHubAPIError, OSError, ValueError) as exc:
        print(json.dumps({"error": str(exc)}, sort_keys=True), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
