#!/usr/bin/env python3
"""Agnostic Dedicated Feature Branch Engine (ADFB).

This first slice validates immutable branch requests, creates deterministic
plans, and exposes a guarded provider-neutral execution contract. No live
provider adapter or authorization authority is implemented here.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path
from typing import Any, Mapping, Protocol

SCHEMA_VERSION = 1
SHA_RE = re.compile(r"^[0-9a-f]{40}$")
PROVIDER_RE = re.compile(r"^[a-z][a-z0-9-]*$")
NAME_RE = re.compile(r"^[a-z0-9][a-z0-9._/-]{0,239}$")
REF_BAD_CHARS_RE = re.compile(r"[\x00-\x20\x7f~^:?*\\\[]")
REF_PREFIX = "refs/heads/"


class RequestError(ValueError):
    """The request is malformed or ambiguous."""


class AdapterError(RuntimeError):
    """A provider operation failed or returned unusable evidence."""


class ProviderAdapter(Protocol):
    """Minimal ref adapter contract; implementations must preserve exact refs."""

    def read_ref(self, repository: Mapping[str, str], ref: str) -> str | None: ...
    def create_ref(self, repository: Mapping[str, str], ref: str, sha: str) -> None: ...


class AuthorizationVerifier(Protocol):
    """Adapter to the sole #1011 authority; never an independent policy engine."""

    def verify(self, decision: Mapping[str, Any], expected: Mapping[str, Any]) -> bool: ...


def _nonblank(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _valid_branch_short_name(value: str) -> bool:
    """Conservative Git branch-name validation without shelling out to Git."""
    if not NAME_RE.fullmatch(value) or value == "@" or value.startswith("/") or value.endswith("/"):
        return False
    if "//" in value or ".." in value or "@{" in value or value.endswith("."):
        return False
    if REF_BAD_CHARS_RE.search(value):
        return False
    components = value.split("/")
    return all(
        component not in ("", ".", "..")
        and not component.startswith(".")
        and not component.endswith(".")
        and not component.endswith(".lock")
        for component in components
    )


def _valid_base_ref(value: str) -> bool:
    return value.startswith(REF_PREFIX) and _valid_branch_short_name(value[len(REF_PREFIX):])


def validate_request(raw: Any) -> dict[str, Any]:
    if not isinstance(raw, dict):
        raise RequestError("request must be a JSON object")
    if raw.get("schema_version") != SCHEMA_VERSION or isinstance(raw.get("schema_version"), bool):
        raise RequestError("schema_version must be integer 1")
    operation_id = raw.get("operation_id")
    if not _nonblank(operation_id):
        raise RequestError("operation_id is required")
    repo = raw.get("repository")
    if not isinstance(repo, dict):
        raise RequestError("repository identity is required")
    provider, owner, name = repo.get("provider"), repo.get("owner"), repo.get("name")
    if not all(_nonblank(v) for v in (provider, owner, name)) or not PROVIDER_RE.fullmatch(provider):
        raise RequestError("repository requires canonical provider, owner, and name")
    base_ref, base_sha = raw.get("base_ref"), raw.get("base_sha")
    if not _nonblank(base_ref) or not _valid_base_ref(base_ref):
        raise RequestError("base_ref must be a valid full refs/heads branch ref")
    if not isinstance(base_sha, str) or not SHA_RE.fullmatch(base_sha):
        raise RequestError("base_sha must be an exact lowercase 40-character commit SHA")
    purpose = raw.get("purpose")
    if not _nonblank(purpose):
        raise RequestError("purpose is required")
    supplied = raw.get("branch_name")
    if supplied is not None and (not isinstance(supplied, str) or not _valid_branch_short_name(supplied)):
        raise RequestError("branch_name must be a safe short Git branch name")
    return {
        "schema_version": SCHEMA_VERSION,
        "operation_id": operation_id.strip(),
        "repository": {"provider": provider, "owner": owner.strip(), "name": name.strip()},
        "base_ref": base_ref,
        "base_sha": base_sha,
        "purpose": purpose.strip(),
        "branch_name": supplied,
    }


def branch_name_for(request: Mapping[str, Any]) -> str:
    if request.get("branch_name"):
        return str(request["branch_name"])
    repo = request["repository"]
    seed = "\0".join((request["operation_id"], repo["provider"], repo["owner"],
                       repo["name"], request["base_sha"], request["purpose"]))
    suffix = hashlib.sha256(seed.encode("utf-8")).hexdigest()[:12]
    slug = re.sub(r"[^a-z0-9]+", "-", request["purpose"].lower()).strip("-")[:36] or "work"
    return f"fsa/{slug}-{suffix}"


def build_plan(raw: Any, *, observed_base_sha: str | None,
               target_exists: bool = False) -> dict[str, Any]:
    request = validate_request(raw)
    branch_ref = REF_PREFIX + branch_name_for(request)
    reasons: list[str] = []
    if observed_base_sha != request["base_sha"]:
        reasons.append("base ref does not resolve to the requested exact commit SHA")
    if target_exists:
        reasons.append("target branch already exists; collisions are never reused or reset")
    return {
        "schema_version": 1,
        "engine": "agnostic-dedicated-feature-branch",
        "operation_id": request["operation_id"],
        "repository": request["repository"],
        "base_ref": request["base_ref"],
        "base_sha": request["base_sha"],
        "branch_ref": branch_ref,
        "operation": "create_branch" if not reasons else "none",
        "status": "planned" if not reasons else "blocked",
        "reasons": reasons,
        "read_only": True,
        "execution": "not_authorized_plan_only",
        "prohibited": ["force_update", "delete", "push_commits", "merge",
                       "workflow_dispatch", "settings_change", "mirror_propagation"],
    }


def execute_create(raw: Any, *, adapter: ProviderAdapter,
                   authorization: AuthorizationVerifier,
                   decision: Mapping[str, Any]) -> dict[str, Any]:
    """Create and verify one branch after an exact #1011 decision.

    The caller must supply the canonical provider adapter and the verifier
    bound to current #1011 evidence. This package supplies neither live
    implementation. No retry occurs after an ambiguous provider outcome.
    """
    request = validate_request(raw)
    repo = request["repository"]
    branch_ref = REF_PREFIX + branch_name_for(request)
    observed_base = adapter.read_ref(repo, request["base_ref"])
    target_before = adapter.read_ref(repo, branch_ref)
    plan = build_plan(request, observed_base_sha=observed_base,
                      target_exists=target_before is not None)
    if plan["status"] != "planned":
        return {**plan, "status": "blocked", "execution": "not_started"}

    # Refresh both refs at the writer boundary. The earlier reads are planning
    # evidence only and may have become stale while the authorization adapter ran.
    base_at_boundary = adapter.read_ref(repo, request["base_ref"])
    target_at_boundary = adapter.read_ref(repo, branch_ref)
    if base_at_boundary != request["base_sha"]:
        return {**plan, "status": "blocked", "execution": "not_started",
                "reasons": ["base ref changed before the writer boundary"]}
    if target_at_boundary is not None:
        return {**plan, "status": "blocked", "execution": "not_started",
                "reasons": ["target branch appeared before the writer boundary"]}

    expected = {
        "operation_id": request["operation_id"],
        "provider": repo["provider"],
        "owner": repo["owner"],
        "repository": repo["name"],
        "mutation_class": "git.branch.create",
        "base_ref": request["base_ref"],
        "base_sha": request["base_sha"],
        "target_ref": branch_ref,
    }
    if not authorization.verify(decision, expected):
        return {**plan, "status": "denied", "execution": "not_started",
                "reasons": ["current #1011 operation-bound authorization was not verified"]}

    try:
        adapter.create_ref(repo, branch_ref, request["base_sha"])
    except Exception as exc:
        # Reconcile once; never blindly retry a possibly accepted create.
        try:
            observed_target = adapter.read_ref(repo, branch_ref)
        except Exception:
            observed_target = None
        if observed_target == request["base_sha"]:
            return {**plan, "status": "ambiguous_present",
                    "execution": "reconciled_without_retry",
                    "verification": "target ref points to requested SHA; creation attribution remains ambiguous"}
        return {**plan, "status": "ambiguous_or_failed",
                "execution": "stopped_no_retry",
                "error": type(exc).__name__,
                "observed_target_sha": observed_target}

    verified_sha = adapter.read_ref(repo, branch_ref)
    if verified_sha != request["base_sha"]:
        return {**plan, "status": "verification_failed",
                "execution": "created_but_not_verified",
                "observed_target_sha": verified_sha}
    return {**plan, "status": "verified",
            "execution": "created_and_read_back_verified",
            "observed_target_sha": verified_sha}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--request", required=True, help="JSON branch request")
    parser.add_argument("--observed-base-sha", help="Exact base SHA from a trusted read-only snapshot")
    parser.add_argument("--target-exists", action="store_true")
    args = parser.parse_args()
    try:
        raw = json.loads(Path(args.request).read_text(encoding="utf-8"))
        result = build_plan(raw, observed_base_sha=args.observed_base_sha,
                            target_exists=args.target_exists)
    except (OSError, json.JSONDecodeError, RequestError) as exc:
        print(f"adfb: {exc}", file=sys.stderr)
        return 2
    sys.stdout.write(json.dumps(result, indent=2, sort_keys=True) + "\n")
    return 0 if result["status"] == "planned" else 1


if __name__ == "__main__":
    raise SystemExit(main())
