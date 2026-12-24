"""Deterministic, offline resolver for FSA memory-citation references.

The resolver never performs network access. Callers must supply a source registry
snapshot obtained through an independently authorized adapter. This module
is a pure evaluator: it does not authenticate that adapter or prove that the
snapshot's access decision is genuine.
"""
from __future__ import annotations

from copy import deepcopy
from datetime import datetime, timezone
from typing import Any, Iterable, Mapping


def _parse_timestamp(value: str) -> datetime:
    if not isinstance(value, str) or not value:
        raise ValueError("timestamp must be a non-empty ISO-8601 string")
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        raise ValueError("timestamp must include a timezone")
    return parsed.astimezone(timezone.utc)


def resolve_citation(
    citation: Mapping[str, Any],
    source_registry: Iterable[Mapping[str, Any]],
    *,
    now: str,
    max_age_seconds: int = 86400,
) -> dict[str, Any]:
    """Return a copy of citation with a fail-closed resolution status.

    Registry entries require source_ref, revision, accessible, withdrawn,
    access_decision_ref and observed_at. Freshness is based on the registry
    observation time, not the source content's modification timestamp. Duplicate
    source refs are ambiguous. No status is upgraded to currently_verified.
    """
    if max_age_seconds < 0:
        raise ValueError("max_age_seconds must be non-negative")
    now_dt = _parse_timestamp(now)
    result = deepcopy(dict(citation))
    source = result.get("source")
    if not isinstance(source, dict) or not isinstance(source.get("source_ref"), str):
        raise ValueError("citation must contain source.source_ref")

    matches = [
        dict(item) for item in source_registry
        if item.get("source_ref") == source["source_ref"]
    ]
    if not matches:
        status = "unresolved"
    elif len(matches) != 1:
        status = "conflicted"
    else:
        item = matches[0]
        required = {"revision", "accessible", "withdrawn", "access_decision_ref", "observed_at"}
        missing = required.difference(item)
        if missing:
            raise ValueError(f"source registry entry missing: {', '.join(sorted(missing))}")
        if item["accessible"] is not True:
            status = "access_denied"
        elif item["withdrawn"] is True:
            status = "withdrawn"
        elif item["revision"] != source.get("source_revision"):
            status = "superseded"
        else:
            observed_at = _parse_timestamp(item["observed_at"])
            age = (now_dt - observed_at).total_seconds()
            if age < 0:
                status = "unresolved"
            elif age > max_age_seconds:
                status = "resolved_stale"
            else:
                status = "resolved_current"

    result["resolution_status"] = status
    return result
