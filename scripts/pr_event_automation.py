#!/usr/bin/env python3
"""Offline, read-only normalization and classification for GitHub PR events."""
from __future__ import annotations
import hashlib
import json
from collections.abc import Iterable, Mapping
from typing import Any

SCHEMA_VERSION = "1.0.0"
PROVIDER = "github"
SUPPORTED_ACTIONS = {
    "pull_request": {"opened", "synchronize", "reopened", "ready_for_review",
        "converted_to_draft", "edited", "closed", "review_requested",
        "review_request_removed", "assigned", "unassigned", "labeled", "unlabeled"},
    "pull_request_review": {"submitted", "edited", "dismissed"},
}

class EventEnvelopeError(ValueError):
    """Raised when an event lacks identity or subject evidence."""

def _required_text(value: Any, field: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise EventEnvelopeError(f"{field} must be a non-empty string")
    if value != value.strip():
        raise EventEnvelopeError(f"{field} must not contain surrounding whitespace")
    return value

def _canonical_digest(value: Mapping[str, Any]) -> str:
    encoded = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()

def normalize_event(event_type: str, delivery_id: str, payload: Mapping[str, Any]) -> dict[str, Any]:
    """Normalize one event without executing its requested action.

    The provider-supplied delivery identity is mandatory. A timestamp or payload hash
    is not substituted for a missing delivery ID.
    """
    event_type = _required_text(event_type, "event_type")
    delivery_id = _required_text(delivery_id, "delivery_id")
    if event_type not in SUPPORTED_ACTIONS:
        raise EventEnvelopeError(f"unsupported event type: {event_type}")
    if not isinstance(payload, Mapping):
        raise EventEnvelopeError("payload must be an object")
    repository = payload.get("repository")
    if not isinstance(repository, Mapping):
        raise EventEnvelopeError("payload.repository must be an object")
    repository_name = _required_text(repository.get("full_name"), "payload.repository.full_name")
    pull_request = payload.get("pull_request")
    if not isinstance(pull_request, Mapping):
        raise EventEnvelopeError("payload.pull_request must be an object")
    number = pull_request.get("number")
    if isinstance(number, bool) or not isinstance(number, int) or number <= 0:
        raise EventEnvelopeError("payload.pull_request.number must be a positive integer")
    base = pull_request.get("base")
    head = pull_request.get("head")
    base = base if isinstance(base, Mapping) else {}
    head = head if isinstance(head, Mapping) else {}
    base_repo = base.get("repo")
    head_repo = head.get("repo")
    base_repo_name = base_repo.get("full_name") if isinstance(base_repo, Mapping) else None
    head_repo_name = head_repo.get("full_name") if isinstance(head_repo, Mapping) else None
    base_ref, base_sha = base.get("ref"), base.get("sha")
    head_ref, head_sha = head.get("ref"), head.get("sha")
    revision_fields = (base_repo_name, head_repo_name, base_ref, base_sha, head_ref, head_sha)
    revision_binding = "complete" if all(isinstance(v, str) and v.strip() for v in revision_fields) else "incomplete"
    action = _required_text(payload.get("action"), "payload.action")
    action_supported = action in SUPPORTED_ACTIONS[event_type]
    sender = payload.get("sender")
    actor = sender.get("login") if isinstance(sender, Mapping) else None
    author = pull_request.get("user")
    author_login = author.get("login") if isinstance(author, Mapping) else None
    created_at = payload.get("created_at")
    if created_at is None and event_type == "pull_request_review":
        review = payload.get("review")
        created_at = review.get("submitted_at") if isinstance(review, Mapping) else None
    if created_at is not None and not isinstance(created_at, str):
        raise EventEnvelopeError("event timestamp must be a string when present")
    identity_material = {"provider": PROVIDER, "repository": repository_name.lower(),
        "event_type": event_type, "delivery_id": delivery_id}
    event_id = _canonical_digest(identity_material)
    return {
        "schema_version": SCHEMA_VERSION, "provider": PROVIDER, "event_type": event_type,
        "delivery_id": delivery_id, "event_id": event_id, "repository": repository_name,
        "pull_request_number": number, "action": action,
        "actor": actor if isinstance(actor, str) else None,
        "pull_request_author": author_login if isinstance(author_login, str) else None,
        "base_repository": base_repo_name if isinstance(base_repo_name, str) else None,
        "base_ref": base_ref if isinstance(base_ref, str) else None,
        "base_sha": base_sha if isinstance(base_sha, str) else None,
        "head_repository": head_repo_name if isinstance(head_repo_name, str) else None,
        "head_ref": head_ref if isinstance(head_ref, str) else None,
        "head_sha": head_sha if isinstance(head_sha, str) else None,
        "revision_binding": revision_binding,
        "event_created_at": created_at,
        "classification": "recognized" if action_supported else "unsupported_action",
        "handling": "record_only" if action_supported and revision_binding == "complete" else "defer",
        "deduplication": "not_checked", "ordering": "not_established",
        "execution_authorized": False, "dispatch_performed": False,
        "provider_write_performed": False,
    }

def classify_batch(events: Iterable[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """Mark duplicate deliveries within this batch, preserving input order.

    This is not a durable replay journal: first_in_batch does not prove that a
    delivery has never been seen in another process or run.
    """
    seen: set[str] = set()
    output: list[dict[str, Any]] = []
    for event in events:
        if not isinstance(event, Mapping):
            raise EventEnvelopeError("each normalized event must be an object")
        event_id = _required_text(event.get("event_id"), "event.event_id")
        item = dict(event)
        if event_id in seen:
            item["deduplication"] = "duplicate_in_batch"
            item["handling"] = "defer"
        else:
            seen.add(event_id)
            item["deduplication"] = "first_in_batch"
        item["ordering"] = "unverified"
        item["execution_authorized"] = False
        item["dispatch_performed"] = False
        item["provider_write_performed"] = False
        output.append(item)
    return output

def summarize(events: Iterable[Mapping[str, Any]]) -> dict[str, Any]:
    """Produce a deterministic read-only summary for normalized batch records."""
    items = list(events)
    counts: dict[str, int] = {}
    for item in items:
        state = str(item.get("handling", "unknown"))
        counts[state] = counts.get(state, 0) + 1
    return {"schema_version": SCHEMA_VERSION, "mode": "offline_read_only",
        "event_count": len(items), "handling_counts": dict(sorted(counts.items())),
        "execution_authorized": False, "dispatch_performed": False,
        "provider_write_performed": False}
