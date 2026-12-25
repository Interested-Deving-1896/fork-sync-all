"""Offline, deterministic selectors for FSA evidence and latest-state engines.

These pure functions consume normalized evidence only. They perform no network
requests, provider writes, approval, or remediation.
"""
from __future__ import annotations

from datetime import datetime
from typing import Any, Iterable


def _result(status: str, candidates: Iterable[dict], *, selected=None, reason=""):
    rows = list(candidates)
    return {
        "status": status,
        "selected": selected,
        "candidate_count": len(rows),
        "complete": status not in {"incomplete"},
        "execution_enabled": False,
        "explanation": reason,
    }


def _valid_sha(value: Any) -> bool:
    return isinstance(value, str) and len(value) in (40, 64) and all(
        char in "0123456789abcdefABCDEF" for char in value
    )


def _parse_time(value: Any):
    if not isinstance(value, str):
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        return parsed if parsed.tzinfo is not None else None
    except ValueError:
        return None


def _ancestor(ancestor: str, descendant: str, by_sha: dict[str, dict]) -> bool:
    """Return whether ancestor is reachable through the supplied parent graph."""
    pending = list(by_sha.get(descendant, {}).get("parent_shas", []))
    seen = set()
    while pending:
        current = pending.pop()
        if current == ancestor:
            return True
        if current in seen:
            continue
        seen.add(current)
        node = by_sha.get(current)
        if node:
            pending.extend(node.get("parent_shas", []))
    return False


def select_latest_commit(candidates, *, complete_history: bool):
    """Select the unique candidate descended from every other candidate.

    Timestamp-only guesses are deliberately prohibited. Missing ancestry or an
    incomplete history returns a fail-closed status.
    """
    rows = list(candidates)
    if not complete_history:
        return _result("incomplete", rows, reason="Commit history is not complete.")
    if not rows:
        return _result("none", rows, reason="No commit candidates were supplied.")
    if any(not _valid_sha(row.get("sha")) for row in rows):
        return _result("incomplete", rows, reason="A candidate lacks a full valid SHA.")
    by_sha = {row["sha"].lower(): row for row in rows}
    if len(by_sha) != len(rows):
        return _result("ambiguous", rows, reason="Duplicate commit identities were supplied.")
    winners = [
        row for row in rows
        if all(
            other["sha"].lower() == row["sha"].lower()
            or other["sha"].lower() in {value.lower() for value in row.get("ancestor_shas", []) if isinstance(value, str)}
            or _ancestor(other["sha"].lower(), row["sha"].lower(), by_sha)
            for other in rows
        )
    ]
    if len(winners) != 1:
        return _result("ambiguous", rows, reason="No unique candidate is proven to descend from every other candidate.")
    return _result("selected", rows, selected=winners[0], reason="Unique ancestry-proven latest commit.")


def select_latest_head(candidates, *, exact_ref: str, complete: bool = True):
    """Resolve one exact ref; never infer a ref from branch names or timestamps."""
    rows = list(candidates)
    if not complete:
        return _result("incomplete", rows, reason="Ref observations are incomplete.")
    if not exact_ref:
        return _result("unsupported", rows, reason="An exact provider-qualified ref is required.")
    matches = [row for row in rows if row.get("ref") == exact_ref]
    if not matches:
        return _result("none", rows, reason="No observation exists for the exact requested ref.")
    if any(not _valid_sha(row.get("sha")) for row in matches):
        return _result("incomplete", rows, reason="The exact ref has an observation without a full SHA.")
    shas = {row["sha"].lower() for row in matches}
    if len(shas) != 1:
        return _result("ambiguous", rows, reason="Conflicting observations exist for the exact ref.")
    return _result("selected", rows, selected=matches[0], reason="Exact ref resolves consistently to one full SHA.")


def select_latest_merge(events, *, complete: bool):
    """Select latest authoritative completed merge event, not a merge candidate."""
    rows = list(events)
    if not complete:
        return _result("incomplete", rows, reason="Merge-event enumeration is incomplete.")
    completed = []
    for row in rows:
        state = row.get("state")
        if state not in {"merged", "completed"}:
            continue
        if not all(row.get(key) for key in ("event_id", "merged_at", "source_change_id", "target_ref")):
            return _result("incomplete", rows, reason="A completed merge event lacks required identity or timestamp fields.")
        timestamp = _parse_time(row["merged_at"])
        if timestamp is None:
            return _result("incomplete", rows, reason="A completed merge event has an invalid timestamp.")
        completed.append((timestamp, row))
    if not completed:
        return _result("none", rows, reason="No authoritative completed merge events were supplied.")
    latest_time = max(item[0] for item in completed)
    winners = [row for timestamp, row in completed if timestamp == latest_time]
    if len(winners) != 1:
        return _result("ambiguous", rows, reason="Multiple completed merge events share the latest timestamp.")
    return _result("selected", rows, selected=winners[0], reason="Unique latest completed merge event.")


def recommend_treatment(finding: dict):
    """Produce a non-executable, approval-gated evidence disposition."""
    evidence = finding.get("evidence")
    confidence = finding.get("confidence")
    if not isinstance(evidence, list) or not evidence:
        disposition = "gather_evidence"
        rationale = "No supporting evidence was supplied."
    elif not finding.get("evidence_complete", False):
        disposition = "gather_evidence"
        rationale = "Evidence collection is incomplete."
    elif confidence in {"stale", "inconclusive"}:
        disposition = "gather_evidence"
        rationale = "Evidence is stale or inconclusive."
    elif confidence == "contradicted":
        disposition = "human_decision"
        rationale = "Evidence conflicts with the finding; human adjudication is required."
    elif confidence == "probable":
        disposition = "human_decision"
        rationale = "The finding is probable but not confirmed."
    elif confidence == "confirmed":
        disposition = "propose_remediation"
        rationale = "Complete supporting evidence confirms the finding; prepare a reviewable proposal only."
    else:
        disposition = "human_decision"
        rationale = "Confidence is missing or unsupported."
    evidence_ids = [item.get("evidence_id") for item in (evidence or []) if isinstance(item, dict) and item.get("evidence_id")]
    return {
        "status": "evaluated",
        "finding_id": finding.get("finding_id"),
        "disposition": disposition,
        "rationale": rationale,
        "evidence_ids": evidence_ids,
        "approval_required": True,
        "execution_enabled": False,
    }
