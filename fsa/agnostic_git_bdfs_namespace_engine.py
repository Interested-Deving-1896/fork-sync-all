"""Offline Git object to BDFS blended-namespace routing contract.

This module plans routes only. It never accesses Git providers, mounts filesystems,
creates BtrFS subvolumes/DwarFS images, or writes to BDFS storage.
"""
from __future__ import annotations

import hashlib
import json
import re
from typing import Any

SCHEMA_VERSION = "1.0"
_SHA = re.compile(r"^[0-9a-f]{40,64}$")
_ALLOWED_PROVIDERS = {"github", "gitlab", "forge"}
_BRANCH_PREFIX = "refs/heads/"
_REVIEW_STATES = {"open", "reopened", "draft", "merged", "closed"}
_SIDE_EFFECTS = {
    "provider_calls": False,
    "remote_fetch": False,
    "git_ref_mutations": False,
    "filesystem_mounts": False,
    "btrfs_subvolume_writes": False,
    "dwarfs_image_writes": False,
    "storage_mutations": False,
}


class RoutingError(ValueError):
    """Raised when an input cannot be routed safely."""


def _required_text(value: Any, field: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise RoutingError(f"{field} must be a non-empty string")
    return value.strip()


def _sha(value: Any, field: str) -> str:
    value = _required_text(value, field).lower()
    if not _SHA.fullmatch(value):
        raise RoutingError(f"{field} must be a full hexadecimal Git object ID")
    return value


def _valid_branch_ref(ref: str) -> bool:
    """Apply Git check-ref-format constraints to a fully qualified branch ref."""
    if not ref.startswith(_BRANCH_PREFIX) or ref == _BRANCH_PREFIX:
        return False
    if ref.startswith("/") or ref.endswith("/") or ref.endswith("."):
        return False
    if any(token in ref for token in ("..", "@{", "//")):
        return False
    forbidden = set(" ~^:?*[") | {chr(92)}
    if any(ord(char) < 32 or ord(char) == 127 or char in forbidden for char in ref):
        return False
    components = ref.split("/")
    if any(not part or part.startswith(".") or part.endswith(".lock") for part in components):
        return False
    return ref != "@"


def _require_branch_ref(value: Any, field: str) -> str:
    ref = _required_text(value, field)
    if value != ref or not _valid_branch_ref(ref):
        raise RoutingError(f"{field} must be a valid fully qualified Git branch ref")
    return ref


def _identity(snapshot: dict[str, Any]) -> dict[str, str]:
    repo = snapshot.get("repository")
    if not isinstance(repo, dict):
        raise RoutingError("repository identity is required")
    provider = _required_text(repo.get("provider"), "repository.provider").lower()
    if provider not in _ALLOWED_PROVIDERS:
        raise RoutingError(f"unsupported provider: {provider}")
    return {
        "provider": provider,
        "provider_instance": _required_text(repo.get("instance"), "repository.instance"),
        "repository_id": _required_text(repo.get("id"), "repository.id"),
        "namespace": _required_text(repo.get("namespace"), "repository.namespace"),
        "name": _required_text(repo.get("name"), "repository.name"),
    }


def plan_routes(snapshot: dict[str, Any]) -> dict[str, Any]:
    """Validate a pinned provider snapshot and return a deterministic route plan."""
    if not isinstance(snapshot, dict):
        raise RoutingError("snapshot must be an object")
    if snapshot.get("schema_version") != SCHEMA_VERSION:
        raise RoutingError("unsupported snapshot schema_version")
    identity = _identity(snapshot)
    operation_id = _required_text(snapshot.get("operation_id"), "operation_id")
    source_revision = _sha(snapshot.get("source_revision"), "source_revision")

    refs = snapshot.get("branch_refs")
    reviews = snapshot.get("reviews")
    if not isinstance(refs, list) or not isinstance(reviews, list):
        raise RoutingError("branch_refs and reviews must be arrays")

    routes: list[dict[str, Any]] = []
    seen_refs: set[str] = set()
    seen_reviews: set[str] = set()
    for item in refs:
        if not isinstance(item, dict):
            raise RoutingError("each branch ref must be an object")
        ref = _require_branch_ref(item.get("ref"), "branch_refs[].ref")
        if ref in seen_refs:
            raise RoutingError(f"duplicate branch ref: {ref}")
        seen_refs.add(ref)
        commit = _sha(item.get("commit_sha"), f"{ref}.commit_sha")
        routes.append({
            "object_type": "git_branch_ref",
            "object_id": ref,
            "commit_sha": commit,
            "pipeline": "dwarfs",
            "representation": "immutable_branch_content",
            "read_only": True,
        })

    for item in reviews:
        if not isinstance(item, dict):
            raise RoutingError("each PR/MR review must be an object")
        provider = _required_text(item.get("provider", identity["provider"]), "reviews[].provider").lower()
        if provider not in _ALLOWED_PROVIDERS or provider != identity["provider"]:
            raise RoutingError("review provider must match the repository provider")
        review_id = _required_text(item.get("id"), "reviews[].id")
        key = f"{provider}:{review_id}"
        if key in seen_reviews:
            raise RoutingError(f"duplicate review identity: {key}")
        seen_reviews.add(key)
        state = _required_text(item.get("state"), f"{key}.state").lower()
        if state not in _REVIEW_STATES:
            raise RoutingError(f"unsupported review state: {state}")
        base_ref = _require_branch_ref(item.get("base_ref"), f"{key}.base_ref")
        head_ref = _require_branch_ref(item.get("head_ref"), f"{key}.head_ref")
        base_sha = _sha(item.get("base_sha"), f"{key}.base_sha")
        head_sha = _sha(item.get("head_sha"), f"{key}.head_sha")
        # A review is a separate provider object, even when head_ref also appears
        # in branch_refs. The Git ref remains DwarFS-routed; this workspace is BtrFS.
        route = {
            "object_type": "pull_request" if provider == "github" else "merge_request",
            "object_id": key,
            "state": state,
            "base_ref": base_ref,
            "base_sha": base_sha,
            "head_ref": head_ref,
            "head_sha": head_sha,
            "pipeline": "btrfs",
            "representation": "isolated_cow_review_workspace",
            "workspace_id": hashlib.sha256(
                f'{identity["provider"]}|{identity["provider_instance"]}|{identity["repository_id"]}|{identity["namespace"]}|{identity["name"]}|{key}|{base_sha}|{head_sha}'.encode()
            ).hexdigest(),
            "read_only_source_refs": True,
            "workspace_writable": state not in {"merged", "closed"},
            "archive_only": state in {"merged", "closed"},
        }
        if state == "merged":
            merge_sha = _sha(item.get("merge_commit_sha"), f"{key}.merge_commit_sha")
            if item.get("merge_verified") is not True:
                raise RoutingError(f"{key} merged state requires merge_verified=true")
            route["merge_commit_sha"] = merge_sha
            route["merge_verified"] = True
            route["branch_reconciliation"] = "separate_verified_dwarfs_step"
        elif item.get("merge_commit_sha") or item.get("merge_verified"):
            raise RoutingError(f"{key} cannot carry merge evidence unless state is merged")
        routes.append(route)

    # Stable ordering makes identical snapshots produce byte-identical plans.
    routes.sort(key=lambda route: (route["pipeline"], route["object_type"], route["object_id"]))
    plan = {
        "schema_version": SCHEMA_VERSION,
        "engine": "agnostic-git-repo-to-bdfs-blended-namespace",
        "operation_id": operation_id,
        "source_revision": source_revision,
        "repository": identity,
        "routes": routes,
        "routing_policy": {
            "branch_refs": "dwarfs",
            "pull_requests": "btrfs",
            "merge_requests": "btrfs",
            "review_head_ref_precedence": "branch_ref_stays_dwarfs_review_object_gets_btrfs_workspace",
            "merge_reconciliation": "separate_verified_step",
        },
        "execution": "offline_plan_only",
        "side_effects": dict(_SIDE_EFFECTS),
    }
    canonical = json.dumps(plan, sort_keys=True, separators=(",", ":"))
    plan["plan_sha256"] = hashlib.sha256(canonical.encode()).hexdigest()
    return plan


def assert_no_side_effects(plan: dict[str, Any]) -> None:
    """Reject a plan whose declared execution mode or side effects are unsafe."""
    if plan.get("execution") != "offline_plan_only":
        raise RoutingError("only offline_plan_only execution is supported")
    if plan.get("side_effects") != _SIDE_EFFECTS:
        raise RoutingError("provider, Git, filesystem, and storage side effects must all be false")
    if any(route.get("pipeline") not in {"dwarfs", "btrfs"} for route in plan.get("routes", [])):
        raise RoutingError("unknown storage pipeline")
