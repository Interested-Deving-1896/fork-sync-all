"""Offline addendum/amendment proposal and revision evaluator.

Records are supplied by the caller; this module does not persist, approve,
authorize, or apply provider/repository mutations.
"""
from __future__ import annotations

import difflib
import hashlib
from typing import Any


def _digest(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def create_change(
    *,
    change_id: str,
    change_type: str,
    source_id: str,
    source_revision: str,
    original_text: str,
    proposed_text: str,
    reason: str,
    author: str,
    affected_sections: list[str],
    prior_records: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Create a proposal without changing the authoritative source.

    Addenda preserve original content and append a supplement. Amendments
    propose replacement content against a pinned source revision. Both retain
    a complete unified diff and content digests.
    """
    if change_type not in {"addendum", "amendment"}:
        raise ValueError("change_type must be addendum or amendment")
    required = {
        "change_id": change_id, "source_id": source_id,
        "source_revision": source_revision, "reason": reason, "author": author,
    }
    if any(not isinstance(v, str) or not v.strip() for v in required.values()):
        raise ValueError("identity, revision, reason, and author are required")
    if not isinstance(original_text, str) or not isinstance(proposed_text, str):
        raise ValueError("original_text and proposed_text must be strings")
    if not proposed_text.strip():
        raise ValueError("proposed_text must be non-empty")
    if not affected_sections or any(not s.strip() for s in affected_sections):
        raise ValueError("at least one affected section is required")

    old_lines = original_text.splitlines(keepends=True)
    new_lines = proposed_text.splitlines(keepends=True)
    diff = "".join(difflib.unified_diff(
        old_lines, new_lines, fromfile=f"{source_id}@{source_revision}",
        tofile=f"{source_id}@proposal:{change_id}"
    ))
    conflicts = []
    for record in prior_records or []:
        if (record.get("source_id") == source_id
                and record.get("source_revision") == source_revision
                and record.get("state") in {"proposed", "in_review", "approved", "adopted"}
                and set(record.get("affected_sections", [])) & set(affected_sections)
                and record.get("change_id") != change_id):
            conflicts.append(record.get("change_id"))

    return {
        "schema_version": "1.0",
        "change_id": change_id,
        "change_type": change_type,
        "source": {"source_id": source_id, "revision": source_revision,
                   "original_sha256": _digest(original_text)},
        "proposal": {"text": proposed_text, "sha256": _digest(proposed_text),
                     "reason": reason, "author": author,
                     "affected_sections": sorted(set(affected_sections))},
        "diff": diff,
        "state": "proposed",
        "conflicts_with": sorted(x for x in conflicts if x),
        "history": [{
            "event": "created", "state": "proposed",
            "source_revision": source_revision,
            "original_sha256": _digest(original_text),
            "proposal_sha256": _digest(proposed_text),
        }],
        "authorization": "not_evaluated",
        "source_mutation": "none",
    }


def transition_change(record: dict[str, Any], *, new_state: str,
                      actor: str, evidence_ref: str) -> dict[str, Any]:
    """Return a new record with an appended transition; never mutate history."""
    allowed = {
        "proposed": {"in_review", "rejected"},
        "in_review": {"approved", "rejected"},
        "approved": {"adopted", "superseded"},
        "adopted": {"superseded"},
        "rejected": set(),
        "superseded": set(),
    }
    current = record.get("state")
    if new_state not in allowed.get(current, set()):
        raise ValueError(f"invalid transition: {current} -> {new_state}")
    if not actor.strip() or not evidence_ref.strip():
        raise ValueError("actor and evidence_ref are required")
    updated = dict(record)
    updated["history"] = list(record.get("history", [])) + [{
        "event": "state_transition", "from": current, "to": new_state,
        "actor": actor, "evidence_ref": evidence_ref,
    }]
    updated["state"] = new_state
    # Approval/adoption are domain workflow states, never mutation authority.
    updated["authorization"] = "not_evaluated"
    updated["source_mutation"] = "none"
    return updated
