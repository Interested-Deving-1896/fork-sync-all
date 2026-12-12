"""Offline tests for deterministic memory-citation source resolution."""
from __future__ import annotations

import pytest

from scripts.memory_citation_resolver import resolve_citation


NOW = "2026-11-30T20:00:00Z"
REF = "opaque://source/record-1"


def citation():
    return {
        "schema_version": 1,
        "citation_id": "cite-1",
        "claim_id": "claim-1",
        "created_at": NOW,
        "retrieved_at": NOW,
        "source": {
            "source_type": "repository_record",
            "source_ref": REF,
            "source_revision": "rev-2",
        },
        "relationship": "supports",
        "epistemic_class": "observed",
        "resolution_status": "unresolved",
    }


def registry(**overrides):
    entry = {
        "source_ref": REF,
        "revision": "rev-2",
        "accessible": True,
        "withdrawn": False,
        "access_decision_ref": "access-check-1",
        "observed_at": "2026-11-30T19:59:00Z",
    }
    entry.update(overrides)
    return [entry]


def test_exact_authorized_fresh_source_resolves_current():
    original = citation()
    resolved = resolve_citation(original, registry(), now=NOW)
    assert resolved["resolution_status"] == "resolved_current"
    assert original["resolution_status"] == "unresolved"


def test_missing_source_reference_stays_unresolved():
    assert resolve_citation(citation(), [], now=NOW)["resolution_status"] == "unresolved"


def test_duplicate_source_references_are_conflicted():
    entries = registry() * 2
    assert resolve_citation(citation(), entries, now=NOW)["resolution_status"] == "conflicted"


def test_inaccessible_source_is_access_denied():
    assert resolve_citation(citation(), registry(accessible=False), now=NOW)["resolution_status"] == "access_denied"


def test_withdrawn_source_is_withdrawn():
    assert resolve_citation(citation(), registry(withdrawn=True), now=NOW)["resolution_status"] == "withdrawn"


def test_revision_mismatch_is_superseded():
    assert resolve_citation(citation(), registry(revision="rev-3"), now=NOW)["resolution_status"] == "superseded"


def test_old_source_is_resolved_stale():
    old = registry(observed_at="2026-11-28T19:00:00Z")
    assert resolve_citation(citation(), old, now=NOW, max_age_seconds=3600)["resolution_status"] == "resolved_stale"


def test_future_dated_source_fails_closed():
    future = registry(observed_at="2026-12-01T00:00:00Z")
    assert resolve_citation(citation(), future, now=NOW)["resolution_status"] == "unresolved"


def test_resolver_never_upgrades_epistemic_class():
    record = citation()
    result = resolve_citation(record, registry(), now=NOW)
    assert result["epistemic_class"] == "observed"
    assert "verified_at" not in result


def test_invalid_registry_entry_fails_closed_with_error():
    with pytest.raises(ValueError, match="missing"):
        resolve_citation(citation(), [{"source_ref": REF}], now=NOW)
