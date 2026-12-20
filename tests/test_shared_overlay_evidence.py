"""Tests for deterministic evidence normalization and batch conflicts."""
import importlib.util
from pathlib import Path
import pytest

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("shared_overlay_evidence", ROOT / "scripts" / "shared_overlay_evidence.py")
E = importlib.util.module_from_spec(SPEC)
assert SPEC and SPEC.loader
SPEC.loader.exec_module(E)


def record(change_id, paths, **extra):
    value = {
        "change_id": change_id,
        "origin_overlay": "macos",
        "revision": "immutable-" + change_id,
        "classification": "base_shared",
        "paths": paths,
        "provenance_verified": True,
        "license_review": "approved",
    }
    value.update(extra)
    return value


def test_non_overlapping_batch_is_normalized_deterministically():
    batch = [record("b", ["kernel/sched.c"]), record("a", ["docs/guide.md"])]
    result = E.normalize_batch(batch)
    assert result["status"] == "normalized"
    assert [x["change_id"] for x in result["records"]] == ["a", "b"]
    assert all(x["conflict"] is False for x in result["records"])
    assert E.normalize_batch(list(reversed(batch))) == result


def test_exact_path_overlap_marks_both_records_conflicted():
    result = E.normalize_batch([
        record("a", ["kernel/sched.c"], conflict=False),
        record("b", ["kernel/sched.c"], conflict=False),
    ])
    assert result["status"] == "conflicts_detected"
    assert result["records"][0]["conflict_with"] == ["b"]
    assert result["records"][1]["conflict_with"] == ["a"]
    assert all(x["conflict"] is True for x in result["records"])


def test_parent_child_overlap_is_conflict():
    result = E.normalize_batch([record("a", ["platform"]), record("b", ["platform/ios/boot.c"])])
    assert all(x["conflict"] for x in result["records"])


def test_rename_old_path_participates_in_conflict_detection():
    result = E.normalize_batch([
        record("a", ["new/name.c"], previous_paths=["old/name.c"]),
        record("b", ["old/name.c"]),
    ])
    assert all(x["conflict"] for x in result["records"])
    assert "previous_paths" not in result["records"][0]


def test_identical_duplicate_is_deduplicated_but_inconsistent_duplicate_rejected():
    item = record("a", ["src/a.c"])
    assert E.normalize_batch([item, item])["record_count"] == 1
    with pytest.raises(E.EvidenceError):
        E.normalize_batch([item, record("a", ["src/b.c"])])


@pytest.mark.parametrize("path", ["", "/etc/passwd", "../outside", "a/../../outside", "a\\b", "~/secret"])
def test_unsafe_paths_rejected(path):
    with pytest.raises(E.EvidenceError):
        E.normalize_batch([record("a", [path])])


def test_invalid_evidence_shape_rejected():
    with pytest.raises(E.EvidenceError):
        E.normalize_batch({"not": "an array"})
    with pytest.raises(E.EvidenceError):
        E.normalize_batch([{"change_id": "missing-fields"}])


def test_input_conflict_assertion_is_never_trusted():
    result = E.normalize_batch([record("a", ["src/a.c"], conflict=True)])
    assert result["records"][0]["conflict"] is False
    assert result["records"][0]["conflict_with"] == []


def test_output_is_proposal_evidence_only():
    result = E.normalize_batch([record("a", ["src/a.c"])])
    assert result["execution"] == "none"
    assert result["repository_mutation"] is False
