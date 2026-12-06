"""Offline branch-boundary contracts for FSA-managed PR/MR work.

This module validates plans and work-product metadata only. It has no provider,
network, credential, dispatch, branch-writing, PR/MR-writing, or merge adapter.
"""
from __future__ import annotations

import hashlib
import json
import re
from typing import Any

SCHEMA_VERSION = 1
PROVIDERS = {"github", "gitlab", "forge"}
SHA_RE = re.compile(r"^(?:[0-9a-f]{40}|[0-9a-f]{64})$")
OPERATION_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{2,127}$")
SAFE_PATH_RE = re.compile(r"^(?!/)(?!.*(?:^|/)\.\.(?:/|$))[A-Za-z0-9._/@+-]+(?:/[A-Za-z0-9._/@+-]+)*$")

TRANSITIONS = {
    "requested": {"branch_prepared", "blocked"},
    "branch_prepared": {"planning", "blocked"},
    "planning": {"dry_run", "blocked"},
    "dry_run": {"changes_staged", "reviewable", "blocked"},
    "changes_staged": {"validation_pending", "reviewable", "blocked"},
    "validation_pending": {"reviewable", "blocked"},
    "reviewable": {"closed", "merged_verified", "blocked"},
    "blocked": set(),
    "closed": set(),
    "merged_verified": set(),
}
PROVIDER_MUTATION_TRANSITIONS = {"branch_prepared"}
ALLOWED_PLAN_OPERATIONS = {"plan", "dry_run", "stage_changes", "request_review", "write_file", "write_plan", "write_dry_run", "write_generated_file", "write_test"}
FORBIDDEN_OPERATIONS = {
    "merge", "auto_merge", "dispatch", "release", "publish", "deploy",
    "settings_write", "secret_write", "credential_write", "mirror_write",
    "delete", "cancel", "force_push",
}


class ContractError(ValueError):
    """Raised when an operation violates the branch-bound contract."""


def _required_text(value: Any, field: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ContractError(f"{field} is required")
    return value


def _sha(value: Any, field: str) -> str:
    text = _required_text(value, field)
    if not SHA_RE.fullmatch(text):
        raise ContractError(f"{field} must be a full 40- or 64-character hex SHA")
    return text


def validate_workspace(workspace: dict[str, Any]) -> dict[str, Any]:
    """Validate exact provider/repository/ref/SHA and operation identity."""
    if not isinstance(workspace, dict):
        raise ContractError("workspace must be an object")
    if type(workspace.get("schema_version")) is not int or workspace["schema_version"] != SCHEMA_VERSION:
        raise ContractError("schema_version must be integer 1")
    provider = _required_text(workspace.get("provider"), "provider").lower()
    if provider not in PROVIDERS:
        raise ContractError("provider must be github, gitlab, or forge")
    repository = _required_text(workspace.get("repository"), "repository")
    if "/" not in repository or repository.startswith("/") or repository.endswith("/"):
        raise ContractError("repository must be a provider-qualified owner/project path")
    base_ref = _required_text(workspace.get("base_ref"), "base_ref")
    operation_branch = _required_text(workspace.get("operation_branch"), "operation_branch")
    if base_ref == operation_branch:
        raise ContractError("operation_branch must differ from base_ref")
    source_sha = _sha(workspace.get("source_sha"), "source_sha")
    head_sha = _sha(workspace.get("head_sha"), "head_sha")
    operation_id = _required_text(workspace.get("operation_id"), "operation_id")
    if not OPERATION_RE.fullmatch(operation_id):
        raise ContractError("operation_id has invalid characters or length")
    state = _required_text(workspace.get("state"), "state")
    if state not in TRANSITIONS:
        raise ContractError("unknown lifecycle state")
    review = workspace.get("review_object")
    if review is not None:
        if not isinstance(review, dict):
            raise ContractError("review_object must be an object or null")
        if review.get("provider") != provider:
            raise ContractError("review_object provider does not match workspace provider")
        if review.get("branch") != operation_branch:
            raise ContractError("review_object branch does not match operation_branch")
        if not isinstance(review.get("id"), (str, int)) or str(review.get("id")).strip() == "":
            raise ContractError("review_object requires a provider-native id")
    if state not in {"requested", "blocked"} and workspace.get("branch_verified") is not True:
        raise ContractError("branch must be positively verified before work starts")
    if workspace.get("base_read_only") is not True:
        raise ContractError("base_read_only must be explicitly true")
    return {
        "provider": provider,
        "repository": repository,
        "base_ref": base_ref,
        "operation_branch": operation_branch,
        "source_sha": source_sha,
        "head_sha": head_sha,
        "operation_id": operation_id,
        "state": state,
        "review_object": review,
    }


def validate_work_product(workspace: dict[str, Any], product: dict[str, Any]) -> dict[str, Any]:
    """Ensure a durable work product is pinned to this operation branch."""
    identity = validate_workspace(workspace)
    if not isinstance(product, dict):
        raise ContractError("work_product must be an object")
    path = _required_text(product.get("path"), "work_product.path")
    if not SAFE_PATH_RE.fullmatch(path) or any(part in {"", ".", ".."} for part in path.split("/")):
        raise ContractError("work_product.path must be a safe repository-relative path")
    if product.get("target_ref") != identity["operation_branch"]:
        raise ContractError("work product target_ref must equal operation_branch")
    if product.get("operation_id") != identity["operation_id"]:
        raise ContractError("work product operation_id mismatch")
    if product.get("source_sha") != identity["source_sha"]:
        raise ContractError("work product source_sha mismatch")
    if product.get("head_sha") != identity["head_sha"]:
        raise ContractError("work product head_sha mismatch")
    if product.get("durable") is not True:
        raise ContractError("work product must be recorded as durable on the operation branch")
    digest = _required_text(product.get("sha256"), "work_product.sha256")
    if not re.fullmatch(r"[0-9a-f]{64}", digest):
        raise ContractError("work_product.sha256 must be a lowercase SHA-256 digest")
    _required_text(product.get("kind"), "work_product.kind")
    return dict(product)


def build_plan(workspace: dict[str, Any], work_products: list[dict[str, Any]], requested_operations: list[str] | None = None) -> dict[str, Any]:
    """Build a deterministic offline plan; never performs provider side effects."""
    identity = validate_workspace(workspace)
    if identity["state"] not in {"branch_prepared", "planning", "dry_run", "changes_staged", "validation_pending", "reviewable"}:
        raise ContractError("planning requires a positively verified PR/MR operation branch")
    if not isinstance(work_products, list):
        raise ContractError("work_products must be an array")
    validated = [validate_work_product(workspace, item) for item in work_products]
    paths = [item["path"] for item in validated]
    if len(paths) != len(set(paths)):
        raise ContractError("duplicate work-product paths are not allowed")
    operations = requested_operations or ["plan", "dry_run", "stage_changes", "request_review"]
    if not isinstance(operations, list) or any(not isinstance(item, str) or not item for item in operations):
        raise ContractError("requested_operations must be an array of non-empty strings")
    forbidden = sorted((set(operations) & FORBIDDEN_OPERATIONS) | (set(operations) - ALLOWED_PLAN_OPERATIONS))
    normalized_products = sorted(validated, key=lambda item: item["path"])
    core = {
        "schema_version": SCHEMA_VERSION,
        "engine": "agnostic-pr-mr-branch-boundary",
        "provider": identity["provider"],
        "repository": identity["repository"],
        "operation_id": identity["operation_id"],
        "base_ref": identity["base_ref"],
        "base_sha": identity["source_sha"],
        "operation_branch": identity["operation_branch"],
        "head_sha": identity["head_sha"],
        "review_object": identity["review_object"],
        "lifecycle_state": identity["state"],
        "operations": sorted(set(operations)),
        "work_products": normalized_products,
        "forbidden_operations_requested": forbidden,
        "status": "blocked" if forbidden else "planned",
        "base_branch_writable": False,
        "provider_mutations": False,
        "merge_authorized": False,
        "dispatch_authorized": False,
        "network_access": False,
        "credential_access": False,
        "side_effects": "none",
        "execution": "offline_plan_only",
    }
    digest = hashlib.sha256(json.dumps(core, sort_keys=True, separators=(",", ":")).encode("utf-8")).hexdigest()
    return {**core, "plan_sha256": digest}


def validate_transition(workspace: dict[str, Any], next_state: str, *, authorization_ref: str | None = None, verification_ref: str | None = None) -> dict[str, str]:
    """Validate a lifecycle transition; this function never performs it."""
    identity = validate_workspace(workspace)
    current = identity["state"]
    if next_state not in TRANSITIONS.get(current, set()):
        raise ContractError(f"invalid lifecycle transition: {current} -> {next_state}")
    if next_state in PROVIDER_MUTATION_TRANSITIONS and not (isinstance(authorization_ref, str) and authorization_ref.strip()):
        raise ContractError("branch preparation requires an external #1011 authorization reference")
    if next_state == "merged_verified" and not (isinstance(verification_ref, str) and verification_ref.strip()):
        raise ContractError("merged_verified requires external merge verification evidence")
    return {"from": current, "to": next_state, "execution": "not_performed"}


def assert_operation_branch(workspace: dict[str, Any], target_ref: str, operation: str) -> None:
    """Reject any FSA-managed write request not targeting the operation branch."""
    identity = validate_workspace(workspace)
    if operation not in {"write_file", "write_plan", "write_dry_run", "write_generated_file", "write_test", "stage_changes"}:
        raise ContractError(f"operation {operation!r} is not an allowed branch-contained write")
    if target_ref != identity["operation_branch"]:
        raise ContractError("all FSA-managed change writes must target operation_branch")


def render_markdown(plan: dict[str, Any]) -> str:
    lines = [
        f"# PR/MR branch-bound plan — {plan['repository']}",
        "",
        f"- Status: **{plan['status']}**",
        f"- Operation: `{plan['operation_id']}`",
        f"- Provider: `{plan['provider']}`",
        f"- Base: `{plan['base_ref']} @ {plan['base_sha']}` (read-only)",
        f"- Operation branch: `{plan['operation_branch']} @ {plan['head_sha']}`",
        f"- Work products: {len(plan['work_products'])}",
        f"- Plan SHA-256: `{plan['plan_sha256']}`",
        "",
        "## Boundary",
        "",
        "- Offline plan only; no network, credentials, provider writes, dispatches, or execution.",
        "- All durable work products are pinned to the operation branch.",
        "- Merge, release, publication, deployment, settings, secrets, cancellation and mirror writes are outside this engine.",
        "- A plan is not authorization; external #1011 and #1240 contracts remain mandatory at writer boundaries.",
        "",
    ]
    if plan["forbidden_operations_requested"]:
        lines += ["## Blocked operations", ""] + [f"- `{item}`" for item in plan["forbidden_operations_requested"]]
    return "\n".join(lines)


__all__ = [
    "ContractError", "assert_operation_branch", "build_plan", "render_markdown",
    "validate_transition", "validate_work_product", "validate_workspace",
]
