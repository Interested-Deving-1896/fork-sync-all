#!/usr/bin/env python3
"""Read-only provider inventory of GitHub Actions and GitLab CI source paths.

Authentication is inherited from the platform adapter's environment variables.
Tokens are never accepted on the command line, serialized, or printed.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import urllib.parse
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
ADAPTER = ROOT / "scripts" / "includes" / "platform-adapter.sh"
SUPPORTED = {"github", "gitlab", "gitea", "forgejo", "codeberg"}
AUTOMATION_PATHS = (
    ".github/workflows/",
    ".github/workflow-templates/",
    ".github/actions/",
    ".gitea/workflows/",
    ".forgejo/workflows/",
    ".gitlab-ci.yml",
    ".gitlab/ci/",
)


class ProviderError(RuntimeError):
    pass


def adapter_call(platform: str, host: str, function: str, *args: str) -> str:
    """Call only an existing read-only adapter function; never invoke writers."""
    if function not in {"pa_api_get", "pa_list_project_coordinates"}:
        raise ProviderError("unsupported adapter operation")
    command = (
        'source "$FSA_ADAPTER"; '
        'pa_init "$1" "$2" >/dev/null || exit 20; '
        'shift 2; '
        f'{function} "$@"'
    )
    env = os.environ.copy()
    env["FSA_ADAPTER"] = str(ADAPTER)
    completed = subprocess.run(
        ["bash", "-c", command, "fsa-provider-inventory", platform, host, *args],
        check=False, capture_output=True, text=True, env=env, timeout=120,
    )
    if completed.returncode:
        raise ProviderError(
            f"adapter {function} failed (exit {completed.returncode}); "
            "provider response omitted"
        )
    return completed.stdout.strip()


def get_json(platform: str, host: str, url: str) -> Any:
    raw = adapter_call(platform, host, "pa_api_get", url)
    try:
        return json.loads(raw)
    except json.JSONDecodeError as exc:
        raise ProviderError("provider returned invalid JSON") from exc


def validate_scope(platform: str, host: str, namespace: str) -> None:
    if not re.fullmatch(r"[A-Za-z0-9_.-]+(?:/[A-Za-z0-9_.-]+)*", namespace):
        raise ProviderError("namespace contains unsupported characters")
    if host:
        parsed = urllib.parse.urlsplit(host)
        if parsed.scheme not in {"https", "http"} or not parsed.netloc or parsed.username or parsed.password or parsed.query or parsed.fragment:
            raise ProviderError("host must be an HTTP(S) base URL without userinfo, query, or fragment")
    if platform not in SUPPORTED:
        raise ProviderError("unsupported provider")


def verify_namespace(platform: str, host: str, namespace: str) -> None:
    base = api_base(platform, host)
    if platform == "github":
        for kind in ("orgs", "users"):
            try:
                payload = get_json(platform, host, f"{base}/{kind}/{encode_path(namespace)}")
                if isinstance(payload, dict) and payload.get("login"):
                    return
            except ProviderError:
                continue
        raise ProviderError("GitHub namespace could not be verified; inventory not claimed complete")
    if platform == "gitlab":
        payload = get_json(platform, host, f"{base}/groups/{encode_path(namespace)}")
        if not isinstance(payload, dict) or "id" not in payload:
            raise ProviderError("GitLab group could not be verified; inventory not claimed complete")
        return
    payload = get_json(platform, host, f"{base}/orgs/{encode_path(namespace)}")
    if not isinstance(payload, dict) or not (payload.get("username") or payload.get("name")):
        raise ProviderError(f"{platform} organization could not be verified; inventory not claimed complete")


def project_coordinates(platform: str, host: str, namespace: str,
                        include_subgroups: bool) -> list[str]:
    raw = adapter_call(
        platform, host, "pa_list_project_coordinates", namespace,
        "true" if include_subgroups else "false",
    )
    return sorted({line.strip() for line in raw.splitlines() if line.strip()})


def encode_path(value: str) -> str:
    return urllib.parse.quote(value, safe="")


def github_tree(platform: str, host: str, project: str) -> tuple[str, list[dict], bool]:
    metadata = get_json(platform, host, f"{api_base(platform, host)}/repos/{project}")
    branch = metadata.get("default_branch")
    if not isinstance(branch, str) or not branch:
        raise ProviderError("repository default branch unavailable")
    ref = get_json(
        platform, host,
        f"{api_base(platform, host)}/repos/{project}/git/ref/heads/{encode_path(branch)}",
    )
    commit = ref.get("object", {}).get("sha")
    if not isinstance(commit, str) or not commit:
        raise ProviderError("repository branch commit unavailable")
    tree = get_json(
        platform, host,
        f"{api_base(platform, host)}/repos/{project}/git/trees/{commit}?recursive=1",
    )
    entries = tree.get("tree")
    if not isinstance(entries, list):
        raise ProviderError("repository tree unavailable")
    return commit, entries, bool(tree.get("truncated", False))


def api_base(platform: str, host: str) -> str:
    if platform == "github":
        return f"{host.rstrip('/')}/api/v3" if host else "https://api.github.com"
    if platform == "gitlab":
        return f"{(host or 'https://gitlab.com').rstrip('/')}/api/v4"
    if platform in {"gitea", "forgejo"}:
        if not host:
            raise ProviderError(f"{platform} requires --host")
        return f"{host.rstrip('/')}/api/v1"
    if platform == "codeberg":
        return f"{(host or 'https://codeberg.org').rstrip('/')}/api/v1"
    raise ProviderError("unsupported provider")


def gitlab_tree(platform: str, host: str, project: str) -> tuple[str, list[dict], bool]:
    base = api_base(platform, host)
    encoded = encode_path(project)
    metadata = get_json(platform, host, f"{base}/projects/{encoded}")
    branch = metadata.get("default_branch")
    if not isinstance(branch, str) or not branch:
        raise ProviderError("repository default branch unavailable")
    branch_data = get_json(
        platform, host,
        f"{base}/projects/{encoded}/repository/branches/{encode_path(branch)}",
    )
    commit = branch_data.get("commit", {}).get("id")
    if not isinstance(commit, str) or not commit:
        raise ProviderError("repository branch commit unavailable")
    entries: list[dict] = []
    page = 1
    while page <= 100:
        payload = get_json(
            platform, host,
            f"{base}/projects/{encoded}/repository/tree"
            f"?recursive=true&per_page=100&page={page}&ref={encode_path(branch)}",
        )
        if not isinstance(payload, list):
            raise ProviderError("repository tree response was not a list")
        entries.extend(payload)
        if len(payload) < 100:
            return commit, entries, False
        page += 1
    return commit, entries, True



def forge_tree(platform: str, host: str, project: str) -> tuple[str, list[dict], bool]:
    base = api_base(platform, host)
    metadata = get_json(platform, host, f"{base}/repos/{project}")
    branch = metadata.get("default_branch")
    if not isinstance(branch, str) or not branch:
        raise ProviderError("repository default branch unavailable")
    branch_data = get_json(
        platform, host,
        f"{base}/repos/{project}/branches/{encode_path(branch)}",
    )
    commit = branch_data.get("commit", {}).get("id") or branch_data.get("commit", {}).get("sha")
    if not isinstance(commit, str) or not commit:
        raise ProviderError("repository branch commit unavailable")
    tree = get_json(
        platform, host,
        f"{base}/repos/{project}/git/trees/{commit}?recursive=true",
    )
    entries = tree.get("tree")
    if not isinstance(entries, list):
        raise ProviderError("repository tree unavailable")
    return commit, entries, bool(tree.get("truncated", False))


def is_automation_path(path: str) -> bool:
    return any(path.startswith(prefix) if prefix.endswith("/") else path == prefix
               for prefix in AUTOMATION_PATHS)


def inventory(platform: str, namespace: str, host: str = "",
              include_subgroups: bool = False, max_projects: int = 100,
              max_files_per_project: int = 500) -> dict:
    validate_scope(platform, host, namespace)
    verify_namespace(platform, host, namespace)
    projects = project_coordinates(platform, host, namespace, include_subgroups)
    discovered_count = len(projects)
    project_limit_hit = discovered_count > max_projects
    projects = projects[:max_projects]
    records: list[dict] = []
    failures: list[dict] = []
    partial = project_limit_hit

    for project in projects:
        try:
            if platform == "github":
                revision, entries, tree_truncated = github_tree(platform, host, project)
            elif platform == "gitlab":
                revision, entries, tree_truncated = gitlab_tree(platform, host, project)
            else:
                revision, entries, tree_truncated = forge_tree(platform, host, project)
            candidates = []
            for entry in entries:
                path = entry.get("path")
                if (entry.get("type") != "blob" or not isinstance(path, str)
                        or not is_automation_path(path)):
                    continue
                candidates.append({
                    "path": path,
                    "object_id": entry.get("sha") or entry.get("id"),
                    "object_type": entry.get("type"),
                    "mode": entry.get("mode"),
                })
            candidates.sort(key=lambda item: item["path"])
            over_limit = len(candidates) > max_files_per_project
            candidates = candidates[:max_files_per_project]
            records.append({
                "provider": platform,
                "namespace": namespace,
                "repository": project,
                "revision": revision,
                "revision_kind": "branch-head-commit",
                "automation_paths": candidates,
                "coverage": {
                    "tree_complete": not tree_truncated and not over_limit,
                    "tree_truncated_by_provider": tree_truncated,
                    "file_limit_reached": over_limit,
                },
            })
            partial = partial or tree_truncated or over_limit
        except (ProviderError, subprocess.SubprocessError, OSError) as exc:
            failures.append({
                "provider": platform, "repository": project,
                "status": "inaccessible-or-unverified",
                "reason": str(exc),
            })
            partial = True

    return {
        "schema_version": "1.0",
        "inventory_kind": "provider-automation-source-path-inventory",
        "provider": platform,
        "namespace": namespace,
        "scope": {
            "repository_count_discovered": discovered_count,
            "repository_limit": max_projects,
            "include_subgroups": include_subgroups,
            "path_prefixes": list(AUTOMATION_PATHS),
            "file_limit_per_repository": max_files_per_project,
        },
        "coverage": "partial" if partial or failures else "complete-for-visible-repositories",
        "repositories": records,
        "failures": failures,
        "safety": {
            "read_only": True,
            "provider_writes": False,
            "automation_executed": False,
            "file_contents_fetched": False,
            "secret_values_collected": False,
            "credentials_serialized": False,
        },
        "limitations": [
            "Only repositories visible to the supplied provider token are discoverable.",
            "This records source paths and provider object IDs, not Marketplace listings or observed executions.",
            "GitHub tree truncation and configured limits are reported as partial coverage.",
            "GitLab pagination is bounded to 100 pages per repository.",
            "Gitea, Forgejo, and Codeberg use the shared Forgejo-compatible v1 API tree contract; deployment-specific API differences may produce explicit inaccessible or partial results.",
        ],
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--platform", choices=sorted(SUPPORTED), required=True)
    parser.add_argument("--namespace", required=True)
    parser.add_argument("--host", default="", help="Optional self-hosted API host")
    parser.add_argument("--include-subgroups", action="store_true")
    parser.add_argument("--max-projects", type=int, default=100)
    parser.add_argument("--max-files-per-project", type=int, default=500)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args(argv)
    if args.max_projects < 1 or args.max_files_per_project < 1:
        parser.error("inventory limits must be positive")
    try:
        result = inventory(
            args.platform, args.namespace, args.host, args.include_subgroups,
            args.max_projects, args.max_files_per_project,
        )
    except (ProviderError, subprocess.SubprocessError, OSError) as exc:
        print(f"provider inventory failed: {exc}", file=sys.stderr)
        return 2
    rendered = json.dumps(result, indent=2, sort_keys=True) + "\n"
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(rendered, encoding="utf-8")
    else:
        sys.stdout.write(rendered)
    return 1 if result["coverage"] != "complete-for-visible-repositories" else 0


if __name__ == "__main__":
    raise SystemExit(main())
