import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("implementation_sequence", ROOT / "scripts" / "implementation_sequence.py")
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


def item(item_id, deps=None, state="planned", **extra):
    return {"id": item_id, "owner": "team-a", "state": state, "depends_on": deps or [], **extra}


def snapshot(*items, **extra):
    return {"schema_version": 1, "source_revisions": {"graph": "abc123", "workstreams": "def456"}, "items": list(items), **extra}


def test_dependency_waves_are_deterministic_and_parallel():
    data = snapshot(item("c", ["a"]), item("b"), item("a"))
    result = MODULE.evaluate(data)
    assert result["status"] == "planned"
    assert result["waves"] == [["a", "b"], ["c"]]
    assert result["execution_authorized"] is False


def test_satisfied_prerequisite_is_not_replanned():
    result = MODULE.evaluate(snapshot(item("done", state="verified"), item("next", ["done"])))
    assert result["waves"] == [["next"]]


def test_missing_prerequisite_fails_closed():
    result = MODULE.evaluate(snapshot(item("work", ["absent"])))
    assert result["status"] == "blocked"
    assert "missing prerequisite" in result["errors"][0]


def test_dependency_cycle_is_reported():
    result = MODULE.evaluate(snapshot(item("a", ["b"]), item("b", ["a"])))
    assert result["status"] == "blocked"
    assert "cycle" in result["errors"][0]


def test_unfinished_non_candidate_prerequisite_blocks():
    result = MODULE.evaluate(snapshot(item("started", state="started"), item("later", ["started"])))
    assert result["status"] == "blocked"


def test_missing_owner_and_invalid_state_are_rejected():
    result = MODULE.evaluate(snapshot({"id": "x", "owner": "", "state": "magic", "depends_on": []}))
    assert result["status"] == "invalid"


def test_stale_source_invalidates_plan():
    result = MODULE.evaluate(snapshot(item("a"), stale_sources=["graph"]))
    assert result["status"] == "inconclusive"


def test_duplicate_ids_are_rejected():
    result = MODULE.evaluate(snapshot(item("a"), item("a")))
    assert result["status"] == "invalid"


def test_exact_source_revisions_are_required():
    data = snapshot(item("a"))
    data["source_revisions"] = {}
    result = MODULE.evaluate(data)
    assert result["status"] == "inconclusive"
    assert "source_revisions" in result["errors"][0]


def test_source_references_must_be_non_empty_strings():
    result = MODULE.evaluate(snapshot(item("a", source_refs=[""])))
    assert result["status"] == "invalid"
