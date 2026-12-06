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

    An addendum appends supplemental text to the pinned source; an amendment
    proposes replacement content. Both preserve source/proposal/result digests
    and a deterministic unified diff.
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
    if (not isinstance(affected_sections, list) or not affected_sections
            or any(not isinstance(s, str) or not s.strip() for s in affected_sections)):
        raise ValueError("at least one affected section is required")

    if change_type == "addendum":
        separator = "" if not original_text or original_text.endswith("\n") else "\n"
        result_text = original_text + separator + proposed_text
        if not result_text.endswith("\n"):
            result_text += "\n"
    else:
        result_text = proposed_text

    diff = "".join(difflib.unified_diff(
        original_text.splitlines(keepends=True),
        result_text.splitlines(keepends=True),
        fromfile=f"{source_id}@{source_revision}",
        tofile=f"{source_id}@proposal:{change_id}",
    ))
    conflicts = []
    for record in prior_records or []:
        prior_source_id = record.get("source_id", record.get("source", {}).get("source_id"))
        prior_revision = record.get("source_revision", record.get("source", {}).get("revision"))
        prior_sections = record.get("affected_sections", record.get("proposal", {}).get("affected_sections", []))
        if (prior_source_id == source_id and prior_revision == source_revision
                and record.get("state") in {"proposed", "in_review", "approved", "adopted"}
                and set(prior_sections) & set(affected_sections)
                and record.get("change_id") != change_id):
            conflicts.append(record.get("change_id"))

    return {
        "schema_version": "1.0",
        "change_id": change_id,
        "change_type": change_type,
        "source": {"source_id": source_id, "revision": source_revision,
                   "original_sha256": _digest(original_text)},
        "proposal": {"text": proposed_text, "sha256": _digest(proposed_text),
                     "result_sha256": _digest(result_text),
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
            "result_sha256": _digest(result_text),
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
    if (not isinstance(actor, str) or not actor.strip()
            or not isinstance(evidence_ref, str) or not evidence_ref.strip()):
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


def preview_adopted_addenda(
    *,
    source_id: str,
    source_revision: str,
    source_text: str,
    expected_source_sha256: str,
    records: list[dict[str, Any]],
) -> dict[str, Any]:
    """Build a deterministic read-only view of adopted addenda for one pinned source.

    Records are applied in caller-supplied order. The function validates source
    identity/revision and original/proposal digests, rejects duplicate IDs and
    non-adopted records, and never writes the source or changes record history.
    """
    if not all(isinstance(value, str) and value.strip()
               for value in (source_id, source_revision)):
        raise ValueError("source identity and immutable revision are required")
    if not isinstance(source_text, str):
        raise ValueError("source_text must be a string")
    if (not isinstance(expected_source_sha256, str)
            or len(expected_source_sha256) != 64
            or any(ch not in "0123456789abcdef" for ch in expected_source_sha256)):
        raise ValueError("expected_source_sha256 must be a lowercase SHA-256 digest")
    actual_source_digest = _digest(source_text)
    if actual_source_digest != expected_source_sha256:
        raise ValueError("source content does not match the pinned digest")
    if not isinstance(records, list):
        raise ValueError("records must be a list")

    rendered = source_text
    seen: set[str] = set()
    applied: list[str] = []
    for record in records:
        if not isinstance(record, dict) or record.get("change_type") != "addendum":
            raise ValueError("only addendum records may be assembled")
        change_id = record.get("change_id")
        source = record.get("source")
        proposal = record.get("proposal")
        if not isinstance(change_id, str) or not change_id or change_id in seen:
            raise ValueError("addendum IDs must be non-empty and unique")
        seen.add(change_id)
        if record.get("state") != "adopted":
            raise ValueError("only adopted addenda may be assembled")
        if not isinstance(source, dict) or (
            source.get("source_id") != source_id
            or source.get("revision") != source_revision
            or source.get("original_sha256") != actual_source_digest
        ):
            raise ValueError("addendum source identity, revision or digest mismatch")
        if not isinstance(proposal, dict):
            raise ValueError("addendum proposal is missing")
        text = proposal.get("text")
        digest = proposal.get("sha256")
        if not isinstance(text, str) or not text.strip() or digest != _digest(text):
            raise ValueError("addendum proposal digest mismatch")
        separator = "" if not rendered or rendered.endswith("\\n") else "\\n"
        rendered += separator + text
        if not rendered.endswith("\\n"):
            rendered += "\\n"
        applied.append(change_id)

    return {
        "status": "preview",
        "source_id": source_id,
        "source_revision": source_revision,
        "source_sha256": actual_source_digest,
        "applied_addenda": applied,
        "result_text": rendered,
        "result_sha256": _digest(rendered),
        "source_mutation": "none",
        "authorization": "not_evaluated",
    }
