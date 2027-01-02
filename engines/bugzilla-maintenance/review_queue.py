"""Deterministic, offline human-review queue for Bugzilla correlation candidates.

The queue consumes reconciliation results only. It does not fetch provider data,
persist state, or perform provider/Bugzilla writes.
"""
from __future__ import annotations

from collections import defaultdict
from typing import Any

_DISPOSITIONS = {"pending", "accepted", "rejected", "needs_more_evidence"}


def build_review_queue(results: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Deduplicate candidates while retaining every evidence item and source."""
    if not isinstance(results, list):
        raise ValueError("results must be a list")
    grouped: dict[tuple[str, str, int, int], list[dict[str, Any]]] = defaultdict(list)
    metadata: dict[tuple[str, str, int, int], dict[str, Any]] = {}
    for result in results:
        if not isinstance(result, dict) or result.get("executed") is not False:
            raise ValueError("only non-executed reconciliation results are accepted")
        provider = result.get("provider")
        repository = result.get("repository", "")
        number = result.get("change_request_number")
        if provider not in {"github", "gitlab"}:
            raise ValueError("unsupported provider")
        if not isinstance(repository, str) or isinstance(number, bool) or not isinstance(number, int) or number <= 0:
            raise ValueError("invalid change-request identity")
        matches = result.get("matches")
        if not isinstance(matches, list):
            raise ValueError("matches must be a list")
        for match in matches:
            bug_id = match.get("bug_id") if isinstance(match, dict) else None
            if isinstance(bug_id, bool) or not isinstance(bug_id, int) or bug_id <= 0:
                raise ValueError("invalid Bugzilla ID")
            if match.get("relationship") != "explicit_reference_candidate":
                raise ValueError("unsupported relationship type")
            key = (provider, repository, number, bug_id)
            metadata[key] = {
                "provider": provider,
                "repository": repository,
                "change_request_number": number,
                "change_request_url": str(result.get("change_request_url", "")),
                "bug_id": bug_id,
                "relationship": "explicit_reference_candidate",
                "confidence": "explicit",
            }
            evidence = match.get("evidence", [])
            if not isinstance(evidence, list):
                raise ValueError("evidence must be a list")
            grouped[key].extend(evidence)

    queue = []
    for key in sorted(grouped):
        unique = []
        seen = set()
        for item in grouped[key]:
            if not isinstance(item, dict):
                raise ValueError("evidence entries must be objects")
            signature = (item.get("source"), item.get("kind"), item.get("text"),
                         item.get("start"), item.get("end"))
            if signature not in seen:
                seen.add(signature)
                unique.append(item)
        entry = dict(metadata[key])
        entry.update({
            "queue_id": f"{key[0]}:{key[1]}#{key[2]}:bugzilla:{key[3]}",
            "disposition": "pending",
            "evidence": unique,
            "audit_events": [],
            "remote_writes": False,
        })
        queue.append(entry)
    return queue


def record_disposition(entry: dict[str, Any], disposition: str, reviewer: str,
                       rationale: str) -> dict[str, Any]:
    """Return a copied queue entry with an appended human-review audit event."""
    if disposition not in _DISPOSITIONS - {"pending"}:
        raise ValueError("disposition must be accepted, rejected, or needs_more_evidence")
    if not isinstance(reviewer, str) or not reviewer.strip():
        raise ValueError("reviewer is required")
    if not isinstance(rationale, str) or not rationale.strip():
        raise ValueError("rationale is required")
    if not isinstance(entry, dict) or entry.get("remote_writes") is not False:
        raise ValueError("invalid queue entry")
    updated = dict(entry)
    events = entry.get("audit_events", [])
    if not isinstance(events, list):
        raise ValueError("audit_events must be a list")
    updated["audit_events"] = [*events, {
        "from": entry.get("disposition", "pending"),
        "to": disposition,
        "reviewer": reviewer.strip(),
        "rationale": rationale.strip(),
        "executed": False,
    }]
    updated["disposition"] = disposition
    updated["remote_writes"] = False
    return updated
