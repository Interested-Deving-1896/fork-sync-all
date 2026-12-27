#!/usr/bin/env python3
"""Validate read-only branch observations and revision-pinned changed-file inventories."""
from __future__ import annotations
import argparse
import json
import re
import sys
from pathlib import PurePosixPath
from typing import Any

class ObservationError(ValueError):
    """Malformed or unsafe observation evidence."""

_SHA = re.compile(r"^(?:[0-9a-fA-F]{40}|[0-9a-fA-F]{64})$")
_ALLOWED_WORKTREE = {"clean", "dirty", "unknown", "not_applicable"}
_ALLOWED_RELATIONSHIPS = {"identical", "ahead", "behind", "diverged", "no_upstream", "unknown"}
_ALLOWED_STATUSES = {"added", "modified", "removed", "renamed", "copied", "changed"}

def _required_text(value: Any, field: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ObservationError(f"{field} must be a non-empty string")
    return value

def _sha(value: Any, field: str, optional: bool = False) -> str | None:
    if optional and value is None:
        return None
    if not isinstance(value, str) or not _SHA.fullmatch(value):
        raise ObservationError(f"{field} must be a full 40- or 64-character hexadecimal SHA")
    return value.lower()

def _safe_git_path(value: Any, field: str) -> str:
    path = _required_text(value, field)
    if path.startswith("/") or chr(92) in path or any(ord(ch) < 32 or ord(ch) == 127 for ch in path):
        raise ObservationError(f"{field} contains an absolute path, backslash, or control character")
    if any(part in ("", ".", "..") for part in path.split("/")):
        raise ObservationError(f"{field} contains an empty, dot, or traversal path component")
    if PurePosixPath(path).is_absolute():
        raise ObservationError(f"{field} must be repository-relative")
    return path

def validate_branch_observation(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict) or type(value.get("schema_version")) is not int or value["schema_version"] != 1:
        raise ObservationError("branch observation must be an object with schema_version 1")
    provider = _required_text(value.get("provider"), "provider").lower()
    if provider not in {"github", "gitlab", "gerrit", "local"}:
        raise ObservationError("provider must be github, gitlab, gerrit, or local")
    repository = _required_text(value.get("repository"), "repository")
    if "/" not in repository:
        raise ObservationError("repository must be owner/name or namespace/project")
    repository_id = value.get("repository_id")
    if not isinstance(repository_id, (str, int)) or isinstance(repository_id, bool) or not str(repository_id):
        raise ObservationError("repository_id must be a stable non-empty provider identifier")
    ref = _required_text(value.get("ref"), "ref")
    if not ref.startswith("refs/heads/") or ref == "refs/heads/":
        raise ObservationError("ref must be a full refs/heads/<branch> name")
    observed_sha = _sha(value.get("observed_sha"), "observed_sha")
    upstream_ref = value.get("upstream_ref")
    upstream_sha = _sha(value.get("upstream_sha"), "upstream_sha", optional=True)
    if upstream_ref is not None:
        _required_text(upstream_ref, "upstream_ref")
        if not upstream_ref.startswith("refs/heads/"):
            raise ObservationError("upstream_ref must be a full refs/heads/<branch> name")
    if (upstream_ref is None) != (upstream_sha is None):
        raise ObservationError("upstream_ref and upstream_sha must be supplied together")
    worktree_state = value.get("worktree_state")
    if not isinstance(worktree_state, str) or worktree_state not in _ALLOWED_WORKTREE:
        raise ObservationError("worktree_state is not recognized")
    relationship = value.get("relationship")
    if not isinstance(relationship, str) or relationship not in _ALLOWED_RELATIONSHIPS:
        raise ObservationError("relationship is not recognized")
    if upstream_ref is None and relationship != "no_upstream":
        raise ObservationError("relationship must be no_upstream when no upstream is recorded")
    if upstream_ref is not None and relationship == "no_upstream":
        raise ObservationError("no_upstream relationship conflicts with upstream evidence")
    observed_at = _required_text(value.get("observed_at"), "observed_at")
    return {
        "schema_version": 1, "provider": provider, "repository": repository,
        "repository_id": str(repository_id), "ref": ref, "observed_sha": observed_sha,
        "upstream_ref": upstream_ref, "upstream_sha": upstream_sha,
        "worktree_state": worktree_state, "relationship": relationship,
        "observed_at": observed_at, "read_only": True, "execution": "none",
    }

def build_changed_file_inventory(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict) or type(value.get("schema_version")) is not int or value["schema_version"] != 1:
        raise ObservationError("changed-file inventory must be an object with schema_version 1")
    repository = _required_text(value.get("repository"), "repository")
    if "/" not in repository:
        raise ObservationError("repository must be owner/name or namespace/project")
    base_sha = _sha(value.get("base_sha"), "base_sha")
    head_sha = _sha(value.get("head_sha"), "head_sha")
    if base_sha == head_sha:
        raise ObservationError("base_sha and head_sha must differ for a changed-file inventory")
    complete = value.get("complete")
    if not isinstance(complete, bool):
        raise ObservationError("complete must be a boolean")
    raw_files = value.get("files")
    if not isinstance(raw_files, list):
        raise ObservationError("files must be an array")
    entries: list[dict[str, Any]] = []
    seen: set[str] = set()
    for index, raw in enumerate(raw_files):
        if not isinstance(raw, dict):
            raise ObservationError(f"files[{index}] must be an object")
        filename = _safe_git_path(raw.get("filename"), f"files[{index}].filename")
        if filename in seen:
            raise ObservationError(f"duplicate changed path: {filename}")
        seen.add(filename)
        status = raw.get("status")
        if not isinstance(status, str) or status not in _ALLOWED_STATUSES:
            raise ObservationError(f"files[{index}].status is not recognized")
        entry = {"filename": filename, "status": status}
        previous = raw.get("previous_filename")
        if status == "renamed":
            entry["previous_filename"] = _safe_git_path(previous, f"files[{index}].previous_filename")
            if entry["previous_filename"] == filename:
                raise ObservationError("renamed file must have distinct old and new paths")
        elif previous is not None:
            raise ObservationError("previous_filename is allowed only for renamed entries")
        entries.append(entry)
    entries.sort(key=lambda item: (item["filename"], item["status"]))
    return {
        "schema_version": 1, "repository": repository, "base_sha": base_sha,
        "head_sha": head_sha, "complete": complete, "files": entries,
        "file_count": len(entries), "status": "complete" if complete else "incomplete",
        "read_only": True, "execution": "none",
    }


def validate_webhook_envelope(value: Any) -> dict[str, Any]:
    """Validate normalized verification evidence; this is not a webhook receiver."""
    if not isinstance(value, dict) or type(value.get("schema_version")) is not int or value["schema_version"] != 1:
        raise ObservationError("webhook envelope must be an object with schema_version 1")
    provider = _required_text(value.get("provider"), "provider").lower()
    if provider not in {"github", "gitlab", "gerrit"}:
        raise ObservationError("webhook provider must be github, gitlab, or gerrit")
    delivery_id = _required_text(value.get("delivery_id"), "delivery_id")
    event_type = _required_text(value.get("event_type"), "event_type")
    if event_type not in {"push", "pull_request", "merge_request", "change"}:
        raise ObservationError("webhook event_type is not allowlisted")
    repository = _required_text(value.get("repository"), "repository")
    if "/" not in repository:
        raise ObservationError("repository must be owner/name or namespace/project")
    repository_id = value.get("repository_id")
    if not isinstance(repository_id, (str, int)) or isinstance(repository_id, bool) or not str(repository_id):
        raise ObservationError("repository_id must be a stable non-empty provider identifier")
    ref = _required_text(value.get("ref"), "ref")
    if not ref.startswith("refs/heads/") or ref == "refs/heads/":
        raise ObservationError("webhook ref must be a full refs/heads/<branch> name")
    commit_sha = _sha(value.get("commit_sha"), "commit_sha")
    event_timestamp = _required_text(value.get("event_timestamp"), "event_timestamp")
    if value.get("signature_verified") is not True:
        raise ObservationError("webhook signature verification is not positively confirmed")
    if value.get("replayed") is not False:
        raise ObservationError("webhook delivery is replayed or replay status is unknown")
    if value.get("allowlisted") is not True:
        raise ObservationError("webhook repository/ref is not positively allowlisted")
    payload_digest = value.get("payload_sha256")
    if not isinstance(payload_digest, str) or not re.fullmatch(r"[0-9a-fA-F]{64}", payload_digest):
        raise ObservationError("payload_sha256 must be a 64-character hexadecimal digest")
    return {
        "schema_version": 1, "provider": provider, "delivery_id": delivery_id,
        "event_type": event_type, "repository": repository, "repository_id": str(repository_id),
        "ref": ref, "commit_sha": commit_sha, "event_timestamp": event_timestamp,
        "signature_verified": True, "replayed": False, "allowlisted": True,
        "payload_sha256": payload_digest.lower(), "status": "verified_envelope_only",
        "read_only": True, "execution": "none",
    }

def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("kind", choices=("branch-observation", "changed-files", "webhook-envelope"))
    parser.add_argument("--input", required=True)
    args = parser.parse_args()
    try:
        with open(args.input, encoding="utf-8") as handle:
            value = json.load(handle)
        result = (validate_branch_observation(value) if args.kind == "branch-observation" else build_changed_file_inventory(value) if args.kind == "changed-files" else validate_webhook_envelope(value))
    except (OSError, json.JSONDecodeError, ObservationError) as exc:
        print(f"git-observation: {exc}", file=sys.stderr)
        return 2
    sys.stdout.write(json.dumps(result, indent=2, sort_keys=True) + "\n")
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
