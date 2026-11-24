#!/usr/bin/env python3
"""Execution-bound commit write coordinator.

This module deliberately contains no forge API client and no local authorization
policy. Every write is delegated to a provider adapter only after the canonical
Execution Boundary Engine has consumed a decision bound to the immutable plan.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Protocol

_SHA = re.compile(r"^[0-9a-f]{40}$")
_OPERATION = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{7,127}$")


class PlanError(ValueError):
    pass


class AuthorizationDenied(PermissionError):
    pass


class PreconditionFailed(RuntimeError):
    pass


class PostconditionFailed(RuntimeError):
    pass


@dataclass(frozen=True)
class CommitWritePlan:
    schema_version: str
    provider: str
    host: str
    repository: str
    branch: str
    expected_parent_sha: str
    tree_sha: str
    message: str
    mutation_class: str
    operation_id: str
    idempotency_key: str
    created_at: str

    @classmethod
    def from_dict(cls, value: dict[str, Any]) -> "CommitWritePlan":
        if not isinstance(value, dict):
            raise PlanError("plan must be a JSON object")
        required = set(cls.__dataclass_fields__)
        if set(value) != required:
            raise PlanError("plan fields mismatch; missing=" +
                            ",".join(sorted(required - set(value))) +
                            " unexpected=" + ",".join(sorted(set(value) - required)))
        if any(not isinstance(value[name], str) for name in required):
            raise PlanError("all plan fields must be strings")
        plan = cls(**value)
        if plan.schema_version != "1.0":
            raise PlanError("unsupported plan schema")
        for name in ("provider", "host", "repository", "branch", "message", "mutation_class"):
            item = getattr(plan, name)
            if not isinstance(item, str) or not item.strip():
                raise PlanError(name + " must be a non-empty string")
        if plan.mutation_class != "git.commit_and_update_ref":
            raise PlanError("unsupported mutation class")
        if not _SHA.fullmatch(plan.expected_parent_sha) or not _SHA.fullmatch(plan.tree_sha):
            raise PlanError("expected_parent_sha and tree_sha must be full lowercase SHA-1 identifiers")
        if not _OPERATION.fullmatch(plan.operation_id) or not _OPERATION.fullmatch(plan.idempotency_key):
            raise PlanError("operation_id and idempotency_key must be stable opaque identifiers")
        try:
            stamp = datetime.fromisoformat(plan.created_at.replace("Z", "+00:00"))
            if stamp.tzinfo is None or stamp.utcoffset() is None:
                raise ValueError()
        except (ValueError, AttributeError):
            raise PlanError("created_at must be timezone-qualified ISO-8601")
        segments = plan.repository.split("/")
        if (len(segments) < 2 or any(not part or part in {".", ".."} or
                any(ord(char) < 32 for char in part) or "\\" in part or " " in part
                for part in segments)):
            raise PlanError("repository identity contains unsafe path segments")
        if (plan.branch.startswith("/") or plan.branch.endswith("/") or "//" in plan.branch
                or plan.branch.endswith(".") or plan.branch.endswith(".lock") or "@{" in plan.branch
                or any(x in plan.branch for x in ("..", "\\", " ", "~", "^", ":", "?", "*", "[", "]"))
                or any(ord(char) < 32 or ord(char) == 127 for char in plan.branch)):
            raise PlanError("branch contains unsupported ref characters")
        return plan

    def digest(self) -> str:
        canonical = json.dumps(asdict(self), sort_keys=True, separators=(",", ":"), ensure_ascii=False)
        return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class CommitReceipt:
    commit_sha: str
    tree_sha: str
    parent_sha: str
    branch: str


class ExecutionBoundaryGate(Protocol):
    """Adapter to the one canonical gate; it must validate and consume once."""
    def authorize_and_consume(self, decision: dict[str, Any], plan: CommitWritePlan,
                              plan_digest: str) -> bool: ...


class CommitProvider(Protocol):
    """Provider adapter contract. apply must use expected_parent_sha as CAS lease."""
    def get_branch_head(self, repository: str, branch: str) -> str: ...
    def apply_commit(self, plan: CommitWritePlan) -> CommitReceipt: ...
    def get_commit(self, repository: str, commit_sha: str) -> CommitReceipt: ...
    def get_branch_head_after_write(self, repository: str, branch: str) -> str: ...


def execute(plan: CommitWritePlan, *, dry_run: bool = True,
            decision: dict[str, Any] | None = None,
            gate: ExecutionBoundaryGate | None = None,
            provider: CommitProvider | None = None) -> dict[str, Any]:
    """Plan by default; execute only through injected gate and provider adapters."""
    digest = plan.digest()
    report: dict[str, Any] = {
        "schema_version": "1.0", "operation_id": plan.operation_id,
        "idempotency_key": plan.idempotency_key, "plan_sha256": digest,
        "repository": plan.repository, "branch": plan.branch,
        "expected_parent_sha": plan.expected_parent_sha, "tree_sha": plan.tree_sha,
        "state": "planned" if dry_run else "blocked", "mutated": False, "errors": []
    }
    if dry_run:
        report["reason"] = "dry_run_default_no_provider_write"
        return report
    if gate is None or provider is None or decision is None:
        raise AuthorizationDenied("canonical gate, provider, and decision are required; no fallback authorization exists")
    # First read is a preflight only. It is not treated as a lock.
    observed = provider.get_branch_head(plan.repository, plan.branch)
    if observed != plan.expected_parent_sha:
        raise PreconditionFailed("branch head does not match expected parent SHA")
    # The canonical gate validates scope, plan digest, expiry, replay and consumes
    # the one-time decision. The provider adapter must enforce CAS at its write.
    if gate.authorize_and_consume(decision, plan, digest) is not True:
        raise AuthorizationDenied("Execution Boundary Engine denied or could not verify the operation")
    # Re-read after authorization to close the preflight/authorization race.
    observed = provider.get_branch_head(plan.repository, plan.branch)
    if observed != plan.expected_parent_sha:
        raise PreconditionFailed("branch head changed after authorization; plan is stale")
    receipt = provider.apply_commit(plan)
    if not isinstance(receipt, CommitReceipt):
        raise PostconditionFailed("provider returned an invalid commit receipt")
    if (not _SHA.fullmatch(receipt.commit_sha) or receipt.tree_sha != plan.tree_sha
            or receipt.parent_sha != plan.expected_parent_sha or receipt.branch != plan.branch):
        raise PostconditionFailed("provider receipt does not match the authorized plan")
    # Independent read-back: accepted write is not verified completion.
    actual = provider.get_commit(plan.repository, receipt.commit_sha)
    ref_head = provider.get_branch_head_after_write(plan.repository, plan.branch)
    if actual != receipt or ref_head != receipt.commit_sha:
        raise PostconditionFailed("provider read-back did not verify commit and target ref")
    report.update({"state": "verified", "mutated": True, "commit_sha": receipt.commit_sha,
                   "postcondition_verified": True})
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plan", required=True, help="JSON commit-write plan")
    parser.add_argument("--execute", action="store_true",
                        help="Request execution; still denied without a real gate/provider adapter")
    args = parser.parse_args()
    try:
        plan = CommitWritePlan.from_dict(json.loads(Path(args.plan).read_text(encoding="utf-8")))
        result = execute(plan, dry_run=not args.execute)
        print(json.dumps(result, indent=2, sort_keys=True))
        return 0 if result["state"] == "planned" else 2
    except (OSError, json.JSONDecodeError, PlanError, AuthorizationDenied,
            PreconditionFailed, PostconditionFailed) as exc:
        print(json.dumps({"state": "blocked", "mutated": False, "errors": [str(exc)]},
                         indent=2, sort_keys=True))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
