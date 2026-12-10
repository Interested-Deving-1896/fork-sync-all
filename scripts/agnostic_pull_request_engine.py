#!/usr/bin/env python3
"""Provider-neutral, side-effect-free pull-request event normalization.

This module deliberately has no provider client, credential handling, workflow
dispatcher, or mutation API. Privileged target operations require an external,
revision-bound Global Authorization Gate decision.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
import hashlib
import json
import re
from typing import Any, Mapping

_SHA = re.compile(r"^[0-9a-fA-F]{40,64}$")
_LOGIN = re.compile(r"^[A-Za-z0-9_.-]{1,100}$")
_ALLOWED_TARGET_OPERATIONS = frozenset({"label", "comment", "request_review"})


class EventValidationError(ValueError):
    """Raised when an event is incomplete, malformed, or contradictory."""


@dataclass(frozen=True)
class PullRequestEvent:
    provider: str
    action: str
    repository: str
    number: int
    source_repository: str
    target_repository: str
    source_ref: str
    target_ref: str
    source_sha: str
    target_sha: str
    actor: str
    is_fork: bool
    is_draft: bool
    is_merged: bool
    is_closed: bool
    delivery_id: str

    def identity(self) -> dict[str, Any]:
        """Stable operation identity bound to the exact observed PR revision."""
        return asdict(self)

    def fingerprint(self) -> str:
        identity = self.identity()
        # Delivery IDs are audit/deduplication metadata, not operation identity:
        # distinct deliveries for the same exact event revision must converge.
        identity.pop("delivery_id", None)
        raw = json.dumps(identity, sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _required_text(value: Any, field: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise EventValidationError(f"{field} must be a non-empty string")
    return value.strip()


def _required_sha(value: Any, field: str) -> str:
    value = _required_text(value, field)
    if not _SHA.fullmatch(value):
        raise EventValidationError(f"{field} must be a full 40-64 character hexadecimal SHA")
    return value.lower()


def _required_bool(value: Any, field: str) -> bool:
    if type(value) is not bool:
        raise EventValidationError(f"{field} must be a boolean")
    return value


def _github(payload: Mapping[str, Any], delivery_id: str) -> PullRequestEvent:
    pr = payload.get("pull_request")
    if not isinstance(pr, Mapping):
        raise EventValidationError("pull_request object is required")
    base = pr.get("base")
    head = pr.get("head")
    if not isinstance(base, Mapping) or not isinstance(head, Mapping):
        raise EventValidationError("pull_request base and head objects are required")
    base_repo = base.get("repo")
    head_repo = head.get("repo")
    user = pr.get("user")
    if not isinstance(base_repo, Mapping) or not isinstance(head_repo, Mapping):
        raise EventValidationError("base.repo and head.repo objects are required")
    if not isinstance(user, Mapping):
        raise EventValidationError("pull_request.user object is required")
    repo = payload.get("repository")
    if not isinstance(repo, Mapping):
        raise EventValidationError("repository object is required")
    source_repository = _required_text(head_repo.get("full_name"), "head.repo.full_name")
    target_repository = _required_text(base_repo.get("full_name"), "base.repo.full_name")
    event_repository = _required_text(repo.get("full_name"), "repository.full_name")
    if target_repository.lower() != event_repository.lower():
        raise EventValidationError("event repository must match pull-request base repository")
    number = payload.get("number")
    if type(number) is not int or number <= 0:
        raise EventValidationError("number must be a positive integer")
    merged = pr.get("merged", False)
    if type(merged) is not bool:
        raise EventValidationError("pull_request.merged must be a boolean")
    state = _required_text(pr.get("state"), "pull_request.state").lower()
    if state not in {"open", "closed"}:
        raise EventValidationError("pull_request.state must be open or closed")
    actor = _required_text(user.get("login"), "pull_request.user.login")
    if not _LOGIN.fullmatch(actor):
        raise EventValidationError("pull_request.user.login has invalid characters")
    return PullRequestEvent(
        provider="github",
        action=_required_text(payload.get("action"), "action"),
        repository=event_repository,
        number=number,
        source_repository=source_repository,
        target_repository=target_repository,
        source_ref=_required_text(head.get("ref"), "head.ref"),
        target_ref=_required_text(base.get("ref"), "base.ref"),
        source_sha=_required_sha(head.get("sha"), "head.sha"),
        target_sha=_required_sha(base.get("sha"), "base.sha"),
        actor=actor,
        is_fork=source_repository.lower() != target_repository.lower(),
        is_draft=_required_bool(pr.get("draft"), "pull_request.draft"),
        is_merged=merged,
        is_closed=state == "closed",
        delivery_id=_required_text(delivery_id, "delivery_id"),
    )


def _gitlab(payload: Mapping[str, Any], delivery_id: str, target_sha_override: str | None) -> PullRequestEvent:
    attrs = payload.get("object_attributes")
    project = payload.get("project")
    source = payload.get("source")
    target = payload.get("target")
    author = payload.get("user")
    if not all(isinstance(x, Mapping) for x in (attrs, project, source, target, author)):
        raise EventValidationError("GitLab MR payload requires object_attributes, project, source, target, and user")
    number = attrs.get("iid")
    if type(number) is not int or number <= 0:
        raise EventValidationError("object_attributes.iid must be a positive integer")
    source_path = _required_text(source.get("path_with_namespace"), "source.path_with_namespace")
    target_path = _required_text(target.get("path_with_namespace"), "target.path_with_namespace")
    project_path = _required_text(project.get("path_with_namespace"), "project.path_with_namespace")
    if project_path.lower() != target_path.lower():
        raise EventValidationError("project must match merge-request target project")
    state = _required_text(attrs.get("state"), "object_attributes.state").lower()
    if state not in {"opened", "closed", "merged"}:
        raise EventValidationError("unsupported or contradictory merge-request state")
    draft = attrs.get("draft", attrs.get("work_in_progress", False))
    if type(draft) is not bool:
        raise EventValidationError("draft/work_in_progress must be a boolean")
    actor = _required_text(author.get("username"), "user.username")
    if not _LOGIN.fullmatch(actor):
        raise EventValidationError("user.username has invalid characters")
    return PullRequestEvent(
        provider="gitlab",
        action=_required_text(attrs.get("action", attrs.get("state")), "object_attributes.action"),
        repository=project_path,
        number=number,
        source_repository=source_path,
        target_repository=target_path,
        source_ref=_required_text(attrs.get("source_branch"), "source_branch"),
        target_ref=_required_text(attrs.get("target_branch"), "target_branch"),
        source_sha=_required_sha(attrs.get("last_commit", {}).get("id") if isinstance(attrs.get("last_commit"), Mapping) else None, "last_commit.id"),
        target_sha=_required_sha(attrs.get("target_project_id_sha") or attrs.get("target_sha"), "target_sha"),
        actor=actor,
        is_fork=source_path.lower() != target_path.lower(),
        is_draft=draft,
        is_merged=state == "merged",
        is_closed=state in {"closed", "merged"},
        delivery_id=_required_text(delivery_id, "delivery_id"),
    )


def normalize_event(
    provider: str, payload: Mapping[str, Any], delivery_id: str,
    *, target_sha: str | None = None,
) -> PullRequestEvent:
    """Normalize a GitHub PR or GitLab MR webhook without performing I/O."""
    if not isinstance(payload, Mapping):
        raise EventValidationError("payload must be an object")
    provider = _required_text(provider, "provider").lower()
    if provider == "github":
        event = _github(payload, delivery_id)
        if target_sha is not None and _required_sha(target_sha, "target_sha") != event.target_sha:
            raise EventValidationError("supplied target_sha does not match GitHub event base SHA")
        return event
    if provider == "gitlab":
        return _gitlab(payload, delivery_id, target_sha)
    raise EventValidationError(f"unsupported provider: {provider}")


def target_operation_is_authorized(
    event: PullRequestEvent,
    operation: str,
    decision: Mapping[str, Any] | None,
) -> bool:
    """Validate an external gate decision; never create or widen authorization."""
    if operation not in _ALLOWED_TARGET_OPERATIONS or not isinstance(decision, Mapping):
        return False
    if decision.get("allow") is not True:
        return False
    if decision.get("operation") != operation:
        return False
    if decision.get("event_fingerprint") != event.fingerprint():
        return False
    if decision.get("target_repository") != event.target_repository:
        return False
    if decision.get("target_sha") != event.target_sha:
        return False
    if decision.get("source_sha") != event.source_sha:
        return False
    if not isinstance(decision.get("decision_id"), str) or not decision["decision_id"].strip():
        return False
    if not isinstance(decision.get("expires_at"), int) or decision["expires_at"] <= 0:
        return False
    # Time validity and one-time consumption are enforced by the external gate.
    return True


def event_to_dict(event: PullRequestEvent) -> dict[str, Any]:
    return event.identity()
