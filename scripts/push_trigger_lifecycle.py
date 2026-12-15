#!/usr/bin/env python3
"""Offline push-trigger event handling and initiation planning.

This module consumes supplied normalized evidence only. It does not listen for
webhooks, push Git refs, emit events, call providers, or dispatch workflows.
"""
from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Iterable, Mapping
from datetime import datetime
from typing import Any

SCHEMA_VERSION = "1.0.0"
SUPPORTED_PROVIDERS = {"github", "gitlab", "gitea", "forgejo"}
ZERO_SHAS = {"0" * 40, "0" * 64}
_SHA = re.compile(r"^(?:[a-fA-F0-9]{40}|[a-fA-F0-9]{64})$")


class PushTriggerError(ValueError):
    """Raised when supplied push evidence or an initiation request is unsafe."""


def _text(value: Any, field: str) -> str:
    if not isinstance(value, str) or not value.strip() or value != value.strip():
        raise PushTriggerError(f"{field} must be a non-empty trimmed string")
    return value


def _sha(value: Any, field: str) -> str:
    value = _text(value, field)
    if not _SHA.fullmatch(value):
        raise PushTriggerError(f"{field} must be a full 40- or 64-character Git object ID")
    return value.lower()


def _ref(value: Any, field: str) -> str:
    """Validate a fully qualified Git branch or tag ref without invoking Git."""
    value = _text(value, field)
    if not (value.startswith("refs/heads/") or value.startswith("refs/tags/")):
        raise PushTriggerError(f"{field} must be a fully qualified refs/heads/* or refs/tags/* name")
    name = value.split("/", 2)[2]
    forbidden = set(" ~^:?*[\\\\")
    if (
        not name
        or name == "@"
        or ".." in name
        or "@{" in name
        or any(ord(char) < 32 or ord(char) == 127 or char in forbidden for char in name)
        or any(not part or part.startswith(".") or part.endswith(".lock") for part in name.split("/"))
        or name.endswith(("/", "."))
    ):
        raise PushTriggerError(f"{field} is not a valid Git branch or tag ref")
    return value


def _sha_pair(before: Any, after: Any, before_field: str, after_field: str) -> tuple[str, str]:
    before_value = _sha(before, before_field)
    after_value = _sha(after, after_field)
    if len(before_value) != len(after_value):
        raise PushTriggerError("before and after object IDs must use the same hash length")
    return before_value, after_value


def _timestamp(value: Any, field: str) -> str:
    value = _text(value, field)
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise PushTriggerError(f"{field} must be an ISO-8601 timestamp") from exc
    if parsed.tzinfo is None:
        raise PushTriggerError(f"{field} must include a timezone")
    return value


def _digest(value: Mapping[str, Any]) -> str:
    raw = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def normalize_push_event(provider: str, delivery_id: str, payload: Mapping[str, Any]) -> dict[str, Any]:
    """Normalize one supplied push delivery; delivery identity is never inferred."""
    provider = _text(provider, "provider").lower()
    if provider not in SUPPORTED_PROVIDERS:
        raise PushTriggerError(f"unsupported provider: {provider}")
    delivery_id = _text(delivery_id, "delivery_id")
    if not isinstance(payload, Mapping):
        raise PushTriggerError("payload must be an object")

    repository = _text(payload.get("repository"), "repository")
    ref = _ref(payload.get("ref"), "ref")
    before_sha, after_sha = _sha_pair(payload.get("before_sha"), payload.get("after_sha"), "before_sha", "after_sha")
    actor = payload.get("actor")
    if actor is not None:
        actor = _text(actor, "actor")
    occurred_at = _timestamp(payload.get("occurred_at"), "occurred_at")
    provenance = payload.get("provenance")
    if not isinstance(provenance, Mapping):
        raise PushTriggerError("provenance must be an object")
    provenance_source = _text(provenance.get("source"), "provenance.source")
    provenance_revision = _text(provenance.get("source_revision"), "provenance.source_revision")
    evidence_digest = _sha(provenance.get("evidence_digest"), "provenance.evidence_digest")
    if len(evidence_digest) != 64:
        raise PushTriggerError("provenance.evidence_digest must be a SHA-256 digest")

    changed_paths = payload.get("changed_paths")
    if changed_paths is not None:
        if not isinstance(changed_paths, list) or any(
            not isinstance(path, str) or not path or path != path.strip()
            for path in changed_paths
        ):
            raise PushTriggerError("changed_paths must be null or a list of non-empty trimmed strings")
        if len(set(changed_paths)) != len(changed_paths):
            raise PushTriggerError("changed_paths must not contain duplicates")
        changed_paths = sorted(changed_paths)

    if before_sha == after_sha:
        change_kind = "no_change_or_unverified"
    elif before_sha in ZERO_SHAS:
        change_kind = "created"
    elif after_sha in ZERO_SHAS:
        change_kind = "deleted"
    else:
        change_kind = "updated"

    identity = {
        "provider": provider,
        "repository": repository.lower(),
        "delivery_id": delivery_id,
    }
    event_id = _digest(identity)
    return {
        "schema_version": SCHEMA_VERSION,
        "provider": provider,
        "event_type": "push",
        "delivery_id": delivery_id,
        "event_id": event_id,
        "repository": repository,
        "ref": ref,
        "ref_kind": "branch" if ref.startswith("refs/heads/") else "tag",
        "before_sha": before_sha,
        "after_sha": after_sha,
        "change_kind": change_kind,
        "actor": actor,
        "occurred_at": occurred_at,
        "changed_paths": changed_paths,
        "path_evidence": "supplied" if changed_paths is not None else "unavailable",
        "provenance": {
            "source": provenance_source,
            "source_revision": provenance_revision,
            "evidence_digest": evidence_digest,
        },
        "deduplication": "not_checked",
        "ordering": "not_established",
        "handling": "record_only" if change_kind != "no_change_or_unverified" else "defer",
        "execution_authorized": False,
        "ref_write_performed": False,
        "event_emitted": False,
        "dispatch_performed": False,
        "provider_write_performed": False,
    }


def classify_push_batch(events: Iterable[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """Detect duplicates within this supplied batch only; no durable replay claim."""
    seen: set[str] = set()
    output: list[dict[str, Any]] = []
    for event in events:
        if not isinstance(event, Mapping):
            raise PushTriggerError("each normalized event must be an object")
        event_id = _sha(event.get("event_id"), "event.event_id")
        if len(event_id) != 64:
            raise PushTriggerError("event.event_id must be a SHA-256 digest")
        item = dict(event)
        if event_id in seen:
            item["deduplication"] = "duplicate_in_batch"
            item["handling"] = "defer"
        else:
            seen.add(event_id)
            item["deduplication"] = "first_in_batch"
        item["ordering"] = "unverified"
        item["execution_authorized"] = False
        item["ref_write_performed"] = False
        item["event_emitted"] = False
        item["dispatch_performed"] = False
        item["provider_write_performed"] = False
        output.append(item)
    return output


def as_trigger_event(event: Mapping[str, Any]) -> dict[str, Any]:
    """Project supplied push evidence into #1550's existing evaluator input shape."""
    if not isinstance(event, Mapping) or event.get("event_type") != "push":
        raise PushTriggerError("event must be a normalized push event")
    ref = _ref(event.get("ref"), "event.ref")
    result: dict[str, Any] = {
        "provider": _text(event.get("provider"), "event.provider"),
        "repository": _text(event.get("repository"), "event.repository"),
        "event_id": _text(event.get("event_id"), "event.event_id"),
        "event_type": "push",
        "paths": event.get("changed_paths"),
    }
    if ref.startswith("refs/heads/"):
        result["branch"] = ref.removeprefix("refs/heads/")
        result["tag"] = ""
    elif ref.startswith("refs/tags/"):
        result["tag"] = ref.removeprefix("refs/tags/")
        result["branch"] = ""
    else:
        raise PushTriggerError("event.ref must be a fully qualified branch or tag ref")
    return result


def build_initiation_plan(request: Mapping[str, Any]) -> dict[str, Any]:
    """Build an immutable dry-run plan; never execute the requested operation."""
    if not isinstance(request, Mapping):
        raise PushTriggerError("request must be an object")
    provider = _text(request.get("provider"), "provider").lower()
    if provider not in SUPPORTED_PROVIDERS:
        raise PushTriggerError(f"unsupported provider: {provider}")
    repository = _text(request.get("repository"), "repository")
    operation = _text(request.get("operation"), "operation")
    if operation not in {"git_ref_update", "native_push_delivery", "workflow_dispatch"}:
        raise PushTriggerError("operation must be git_ref_update, native_push_delivery, or workflow_dispatch")

    ref = _ref(request.get("ref"), "ref")
    before_sha, after_sha = _sha_pair(request.get("expected_before_sha"), request.get("proposed_after_sha"), "expected_before_sha", "proposed_after_sha")
    if before_sha == after_sha:
        raise PushTriggerError("expected_before_sha and proposed_after_sha must differ")
    if operation == "workflow_dispatch":
        workflow_id = _text(request.get("workflow_id"), "workflow_id")
    else:
        workflow_id = None
    inputs_digest = request.get("inputs_digest")
    if inputs_digest is not None:
        inputs_digest = _sha(inputs_digest, "inputs_digest")
        if len(inputs_digest) != 64:
            raise PushTriggerError("inputs_digest must be a SHA-256 digest")
    reason = _text(request.get("reason"), "reason")

    plan_core = {
        "schema_version": SCHEMA_VERSION,
        "provider": provider,
        "repository": repository,
        "operation": operation,
        "ref": ref,
        "expected_before_sha": before_sha,
        "proposed_after_sha": after_sha,
        "workflow_id": workflow_id,
        "inputs_digest": inputs_digest,
        "reason": reason,
    }
    return {
        **plan_core,
        "plan_digest": _digest(plan_core),
        "mode": "offline_dry_run",
        "authorization_state": "not_requested",
        "execution_authorized": False,
        "ref_write_performed": False,
        "event_emitted": False,
        "dispatch_performed": False,
        "provider_write_performed": False,
        "next_owner": {
            "git_ref_update": "#987 and applicable final writer boundary",
            "native_push_delivery": "provider event-delivery owner; no emitter in this module",
            "workflow_dispatch": "#1136 after a separate #1011 decision",
        }[operation],
    }
