#!/usr/bin/env python3
"""Read-only provider inventory of GitHub Actions and GitLab CI source paths.

Authentication is inherited from the platform adapter's environment variables.
Tokens are never accepted on the command line, serialized, or printed.
"""
from __future__ import annotations

import argparse
import json
import os
import posixpath
import re
import subprocess
import sys
import urllib.parse
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parents[1]
ADAPTER = ROOT / "scripts" / "includes" / "platform-adapter.sh"
MAX_SOURCE_FILE_BYTES = 2 * 1024 * 1024
SUPPORTED = {"github", "gitlab", "gitea", "forgejo", "codeberg"}
AUTOMATION_PATHS = (
    ".github/workflows/",
    ".github/workflow-templates/",
    ".github/actions/",
    ".gitea/workflows/",
    ".forgejo/workflows/",
    ".gitea/actions/",
    ".forgejo/actions/",
    ".gitlab-ci.yml",
    ".gitlab/ci/",
    "**/action.yml",
    "**/action.yaml",
)


class ProviderError(RuntimeError):
    pass


def adapter_call(platform: str, host: str, function: str, *args: str) -> str:
    """Call only an existing read-only adapter function; never invoke writers."""
    if function not in {"pa_api_get", "pa_list_project_coordinates", "pa_read_project_file"}:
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


def marketplace_action_evidence(platform: str, paths: list[dict]) -> dict:
    """Report only Marketplace-relevant source metadata presence, never listing membership."""
    if platform != "github":
        return {
            "platform": "not-applicable",
            "root_action_metadata_paths": [],
            "nested_action_metadata_paths": [],
            "candidate_state": "not-applicable",
            "listing_state": "not-verified",
            "visibility_state": "not-queried",
        }
    action_paths = sorted(
        item["path"] for item in paths
        if isinstance(item.get("path"), str)
        and item["path"].rsplit("/", 1)[-1] in {"action.yml", "action.yaml"}
    )
    root_paths = [path for path in action_paths if "/" not in path]
    nested_paths = [path for path in action_paths if "/" in path]
    if len(root_paths) == 1:
        candidate = "single-root-action-metadata-candidate"
    elif not root_paths:
        candidate = "no-root-action-metadata"
    else:
        candidate = "ambiguous-multiple-root-action-metadata"
    return {
        "platform": "github-marketplace-actions",
        "root_action_metadata_paths": root_paths,
        "nested_action_metadata_paths": nested_paths,
        "candidate_state": candidate,
        "listing_state": "not-verified",
        "visibility_state": "not-queried",
    }


def is_automation_path(path: str) -> bool:
    if path in {"action.yml", "action.yaml"} or path.endswith(("/action.yml", "/action.yaml")):
        return True
    return any(path.startswith(prefix) if prefix.endswith("/") else path == prefix
               for prefix in AUTOMATION_PATHS if not prefix.startswith("**/"))



def read_project_file(platform: str, host: str, project: str,
                      path: str, revision: str) -> str:
    if "/" not in project:
        raise ProviderError("repository coordinate is incomplete")
    namespace, repository = project.rsplit("/", 1)
    return adapter_call(
        platform, host, "pa_read_project_file",
        namespace, repository, path, revision,
    )


def sanitize_reference(reference: str) -> str:
    if "://" in reference:
        parsed = urllib.parse.urlsplit(reference)
        if parsed.scheme and parsed.hostname:
            return f"{parsed.scheme}://{parsed.hostname}/<redacted>"
        return "<redacted-reference>"
    if re.fullmatch(r"[A-Za-z0-9_.@/+-]{1,512}", reference):
        return reference
    return "<redacted-reference>"


def sanitize_revision(revision: str | None) -> str | None:
    if revision is None:
        return None
    if re.fullmatch(r"[0-9a-fA-F]{40}", revision):
        return revision
    if re.fullmatch(r"[A-Za-z0-9._/-]{1,128}", revision):
        return revision
    return "<redacted>"


def split_action_ref(reference: str) -> tuple[str, str | None]:
    if reference.startswith("./") or "://" in reference or "@" not in reference:
        return reference, None
    target, revision = reference.rsplit("@", 1)
    return target, revision or None


def local_target_path(reference: str, known_objects: dict[str, str]) -> tuple[str | None, str, str | None]:
    if not reference.startswith("./"):
        return None, "external-or-provider-native", None
    path = posixpath.normpath(reference[2:])
    candidates = [path, path + "/action.yml", path + "/action.yaml"]
    for candidate in candidates:
        if candidate in known_objects:
            return candidate, "resolved-local", known_objects[candidate]
    return path, "local-unresolved", None


def github_consumer_edges(document: Any, consumer_path: str,
                          known_objects: dict[str, str]) -> list[dict]:
    if not isinstance(document, dict):
        return []
    jobs = document.get("jobs", {})
    if not isinstance(jobs, dict):
        return []
    edges: list[dict] = []
    for job_id, job in jobs.items():
        if not isinstance(job, dict):
            continue
        references: list[tuple[str, str, str]] = []
        if isinstance(job.get("uses"), str):
            references.append((job["uses"], str(job_id), "reusable_workflow"))
        steps = job.get("steps", [])
        if isinstance(steps, list):
            for index, step in enumerate(steps):
                if isinstance(step, dict) and isinstance(step.get("uses"), str):
                    references.append((step["uses"], f"{job_id}.steps[{index}]", "action_reference"))
        for reference, unit, relationship in references:
            target, revision = split_action_ref(reference)
            target_path, resolution, object_id = local_target_path(reference, known_objects)
            if reference.startswith("docker://"):
                relationship = "container_action"
            elif target_path and relationship == "action_reference":
                relationship = "local_action"
            elif target_path and relationship == "reusable_workflow":
                relationship = "local_reusable_workflow"
            edges.append({
                "consumer_path": consumer_path,
                "consumer_unit": unit,
                "relationship": relationship,
                "reference": sanitize_reference(reference),
                "target": target_path if target_path else sanitize_reference(target),
                "revision": sanitize_revision(revision),
                "revision_immutable": bool(revision and re.fullmatch(r"[0-9a-fA-F]{40}", revision)),
                "target_path": target_path,
                "target_object_id": object_id,
                "resolution": resolution,
            })
    action_steps = document.get("runs", {}).get("steps", []) if isinstance(document.get("runs"), dict) else []
    if isinstance(action_steps, list):
        for index, step in enumerate(action_steps):
            if isinstance(step, dict) and isinstance(step.get("uses"), str):
                reference = step["uses"]
                target, revision = split_action_ref(reference)
                target_path, resolution, object_id = local_target_path(reference, known_objects)
                edges.append({
                    "consumer_path": consumer_path,
                    "consumer_unit": f"runs.steps[{index}]",
                    "relationship": "local_action_dependency" if target_path else "action_dependency",
                    "reference": sanitize_reference(reference),
                    "target": target_path if target_path else sanitize_reference(target),
                    "revision": sanitize_revision(revision),
                    "revision_immutable": bool(revision and re.fullmatch(r"[0-9a-fA-F]{40}", revision)),
                    "target_path": target_path,
                    "target_object_id": object_id,
                    "resolution": resolution,
                })
    return edges


def gitlab_consumer_edges(document: Any, consumer_path: str,
                          known_objects: dict[str, str]) -> list[dict]:
    if not isinstance(document, dict):
        return []
    raw = document.get("include") or []
    includes = raw if isinstance(raw, list) else [raw]
    edges: list[dict] = []
    for index, entry in enumerate(includes):
        target = ""
        revision = None
        target_path = None
        object_id = None
        resolution = "external-or-provider-native"
        if isinstance(entry, str):
            target = entry
        elif isinstance(entry, dict):
            if isinstance(entry.get("local"), str):
                target = entry["local"]
                target_path = posixpath.normpath(target.lstrip("/"))
                if target_path in known_objects:
                    resolution = "resolved-local"
                    object_id = known_objects[target_path]
                else:
                    resolution = "local-unresolved"
            elif isinstance(entry.get("project"), str):
                raw_files = entry.get("file", [])
                file_items = raw_files if isinstance(raw_files, list) else [raw_files]
                safe_files = [
                    sanitize_reference(item) for item in file_items if isinstance(item, str)
                ]
                target = sanitize_reference(entry["project"]) + "," + ",".join(safe_files)
                revision = entry.get("ref") if isinstance(entry.get("ref"), str) else None
            else:
                for key in ("remote", "template", "component"):
                    if isinstance(entry.get(key), str):
                        target = entry[key]
                        break
        if not target:
            continue
        edges.append({
            "consumer_path": consumer_path,
            "consumer_unit": f"include[{index}]",
            "relationship": "gitlab_pipeline_include",
            "reference": sanitize_reference(target),
            "target": target_path if target_path else sanitize_reference(target),
            "revision": sanitize_revision(revision),
            "revision_immutable": bool(revision and re.fullmatch(r"[0-9a-fA-F]{40}", revision)),
            "target_path": target_path,
            "target_object_id": object_id,
            "resolution": resolution,
        })
    return edges


def is_consumer_definition(path: str) -> bool:
    return (
        path.startswith((".github/workflows/", ".github/workflow-templates/",
                         ".gitea/workflows/", ".forgejo/workflows/",
                         ".gitlab/ci/"))
        or (path.startswith((".github/actions/", ".gitea/actions/", ".forgejo/actions/"))
            and path.endswith(("action.yml", "action.yaml")))
        or path == ".gitlab-ci.yml"
    )


def resolve_cross_repository_edges(records: list[dict], platform: str,
                                   failed_projects: set[str] | None = None,
                                   unscanned_projects: set[str] | None = None) -> None:
    """Resolve only positive references to repositories/assets in this bounded inventory."""
    failed_projects = failed_projects or set()
    unscanned_projects = unscanned_projects or set()
    repository_tree_complete = {
        record["repository"]: record.get("coverage", {}).get("tree_complete", False)
        for record in records
    }
    repository_paths = {
        record["repository"]: {
            item["path"]: item.get("object_id")
            for item in record.get("automation_paths", [])
            if isinstance(item, dict) and isinstance(item.get("path"), str)
        }
        for record in records
    }
    for record in records:
        for edge in record.get("consumer_edges", []):
            if edge.get("resolution") != "external-or-provider-native":
                continue
            target = edge.get("target")
            if not isinstance(target, str) or "://" in target:
                continue
            repository = None
            candidates: list[str] = []
            if platform == "github":
                parts = target.split("/")
                if len(parts) < 2:
                    continue
                repository = "/".join(parts[:2])
                suffix = "/".join(parts[2:])
                if suffix:
                    candidates = [suffix, suffix + "/action.yml", suffix + "/action.yaml"]
                else:
                    candidates = ["action.yml", "action.yaml"]
            elif platform == "gitlab":
                repository, separator, files = target.partition(",")
                if separator and files:
                    file_paths = [item for item in files.split(",") if item]
                    if len(file_paths) == 1:
                        candidates = file_paths
            if repository in failed_projects:
                edge["target_repository"] = repository
                edge["resolution"] = "repository-inaccessible-or-unverified"
                continue
            if repository in unscanned_projects:
                edge["target_repository"] = repository
                edge["resolution"] = "repository-discovered-not-inventoried"
                continue
            if repository not in repository_paths:
                continue
            edge["target_repository"] = repository
            path_index = repository_paths[repository]
            match = next((path for path in candidates if path in path_index), None)
            if match:
                edge["target_path"] = match
                edge["target_object_id"] = path_index[match]
                edge["resolution"] = "resolved-cross-repository"
            elif not repository_tree_complete.get(repository, False):
                edge["resolution"] = "repository-visible-inventory-incomplete"
            else:
                edge["resolution"] = "repository-visible-asset-unresolved"


def inventory(platform: str, namespace: str, host: str = "",
              include_subgroups: bool = False, max_projects: int = 100,
              max_files_per_project: int = 500,
              max_content_files_per_project: int = 25,
              project_offset: int = 0) -> dict:
    validate_scope(platform, host, namespace)
    if project_offset < 0:
        raise ProviderError("project offset must be non-negative")
    verify_namespace(platform, host, namespace)
    all_projects = project_coordinates(platform, host, namespace, include_subgroups)
    discovered_count = len(all_projects)
    selected_projects = all_projects[project_offset:project_offset + max_projects]
    project_limit_hit = project_offset > 0 or project_offset + len(selected_projects) < discovered_count
    projects = selected_projects
    records: list[dict] = []
    failures: list[dict] = []
    partial = project_limit_hit
    any_contents_fetched = False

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
                if (entry.get("type") != "blob" or entry.get("mode") == "120000"
                        or not isinstance(path, str) or not is_automation_path(path)):
                    continue
                candidates.append({
                    "path": path,
                    "object_id": entry.get("sha") or entry.get("id"),
                    "object_type": entry.get("type"),
                    "mode": entry.get("mode"),
                    "size": entry.get("size") if isinstance(entry.get("size"), int) else None,
                })
            candidates.sort(key=lambda item: item["path"])
            over_limit = len(candidates) > max_files_per_project
            candidates = candidates[:max_files_per_project]
            known_objects = {
                item["path"]: item["object_id"] for item in candidates
                if item["object_id"]
            }
            consumer_files = [item for item in candidates if is_consumer_definition(item["path"])]
            content_limit_hit = len(consumer_files) > max_content_files_per_project
            consumer_files = consumer_files[:max_content_files_per_project]
            consumer_edges: list[dict] = []
            content_errors: list[dict] = []
            parsed_count = 0
            attempted_count = 0
            for item in consumer_files:
                if isinstance(item.get("size"), int) and item["size"] > MAX_SOURCE_FILE_BYTES:
                    content_errors.append({
                        "path": item["path"],
                        "code": "source_too_large",
                    })
                    continue
                try:
                    attempted_count += 1
                    source_text = read_project_file(
                        platform, host, project, item["path"], revision
                    )
                    any_contents_fetched = True
                    if len(source_text.encode("utf-8")) > MAX_SOURCE_FILE_BYTES:
                        content_errors.append({
                            "path": item["path"],
                            "code": "source_too_large",
                        })
                        continue
                    document = yaml.safe_load(source_text)
                    parsed_count += 1
                    if item["path"].startswith((".github/", ".gitea/", ".forgejo/")):
                        consumer_edges.extend(github_consumer_edges(
                            document, item["path"], known_objects
                        ))
                    else:
                        consumer_edges.extend(gitlab_consumer_edges(
                            document, item["path"], known_objects
                        ))
                except (ProviderError, subprocess.SubprocessError, OSError, UnicodeError):
                    content_errors.append({
                        "path": item["path"],
                        "code": "source_content_unavailable",
                    })
                except yaml.YAMLError:
                    content_errors.append({
                        "path": item["path"],
                        "code": "yaml_parse_error",
                    })
            consumer_edges.sort(key=lambda edge: (
                edge["consumer_path"], edge["consumer_unit"], edge["reference"]
            ))
            content_complete = not content_limit_hit and not content_errors and not tree_truncated and not over_limit
            partial = partial or not content_complete
            records.append({
                "provider": platform,
                "namespace": namespace,
                "repository": project,
                "revision": revision,
                "revision_kind": "branch-head-commit",
                "automation_paths": candidates,
                "marketplace_evidence": marketplace_action_evidence(platform, candidates),
                "consumer_edges": consumer_edges,
                "content_errors": content_errors,
                "content_coverage": {
                    "complete": content_complete,
                    "files_considered": len([
                        item for item in candidates if is_consumer_definition(item["path"])
                    ]),
                    "files_attempted": attempted_count,
                    "files_parsed": parsed_count,
                    "limit_reached": content_limit_hit,
                },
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

    failed_projects = {item["repository"] for item in failures}
    inventoried_projects = {item["repository"] for item in records}
    unscanned_projects = set(all_projects) - inventoried_projects - failed_projects
    resolve_cross_repository_edges(records, platform, failed_projects, unscanned_projects)

    return {
        "schema_version": "1.0",
        "inventory_kind": "provider-automation-source-path-inventory",
        "provider": platform,
        "namespace": namespace,
        "scope": {
            "repository_count_discovered": discovered_count,
            "repository_count_selected": len(records) + len(failures),
            "repository_limit": max_projects,
            "project_offset": project_offset,
            "include_subgroups": include_subgroups,
            "path_prefixes": list(AUTOMATION_PATHS),
            "file_limit_per_repository": max_files_per_project,
            "content_file_limit_per_repository": max_content_files_per_project,
        },
        "coverage": "partial" if partial or failures else "complete-for-visible-repositories",
        "repositories": records,
        "failures": failures,
        "safety": {
            "read_only": True,
            "provider_writes": False,
            "automation_executed": False,
            "file_contents_fetched": any_contents_fetched,
            "file_contents_processed_in_memory": True,
            "file_contents_persisted": False,
            "secret_values_collected": False,
            "credentials_serialized": False,
        },
        "limitations": [
            "Only repositories visible to the supplied provider token are discoverable.",
            "This records source paths and provider object IDs, not Marketplace listings or observed executions.",
            "GitHub tree truncation and configured limits are reported as partial coverage.",
            "Selected workflow and pipeline YAML files are fetched at the pinned commit and parsed in memory only; source values are not serialized or persisted.",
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
    parser.add_argument("--max-content-files-per-project", type=int, default=25)
    parser.add_argument("--project-offset", type=int, default=0,
                        help="Zero-based repository offset for bounded namespace batches")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args(argv)
    if (args.max_projects < 1 or args.max_files_per_project < 1
            or args.max_content_files_per_project < 1 or args.project_offset < 0):
        parser.error("inventory limits must be positive and project offset non-negative")
    try:
        result = inventory(
            args.platform, args.namespace, args.host, args.include_subgroups,
            args.max_projects, args.max_files_per_project,
            args.max_content_files_per_project, args.project_offset,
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
