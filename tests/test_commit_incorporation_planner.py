"""Tests for the read-only commit incorporation planner."""
import importlib.util
from pathlib import Path

MODULE = Path(__file__).resolve().parents[1] / "scripts" / "commit_incorporation_planner.py"
spec = importlib.util.spec_from_file_location("commit_incorporation_planner", MODULE)
planner = importlib.util.module_from_spec(spec)
spec.loader.exec_module(planner)

def change(cid, patch, paths=None, dependencies=None, verified=True):
    return {"change_id": cid, "source_repository": "source/" + cid,
            "source_ref": "refs/heads/main", "commit_sha": cid * 8,
            "patch_id": patch, "paths": paths or [cid + ".txt"],
            "dependencies": dependencies or [], "verified": verified}

def payload(changes):
    return {"target": {"repository": "target/mono", "ref": "refs/heads/main",
            "expected_sha": "a" * 40, "observed_sha": "a" * 40,
            "direction": "repositories_to_monorepo"}, "changes": changes,
            "target_patch_ids": []}

def test_plan_is_deterministic_and_read_only():
    data = payload([change("b", "p2", dependencies=["a"]), change("a", "p1")])
    first = planner.plan(data)
    assert first == planner.plan(data)
    assert first["proposed_order"] == ["a", "b"]
    assert first["mutation_performed"] is False

def test_patch_already_on_target_is_not_reincorporated():
    data = payload([change("a", "existing")])
    data["target_patch_ids"] = ["existing"]
    assert planner.plan(data)["changes"][0]["status"] == "already_incorporated"

def test_patch_equivalent_changes_are_deduplicated():
    result = planner.plan(payload([change("a", "same"), change("b", "same")]))
    assert next(x for x in result["changes"] if x["change_id"] == "b")["status"] == "duplicate"

def test_stale_target_blocks_all_changes():
    data = payload([change("a", "p1")])
    data["target"]["observed_sha"] = "b" * 40
    assert planner.plan(data)["changes"][0]["reason"] == "stale_target_ref"

def test_unverified_source_is_blocked():
    result = planner.plan(payload([change("a", "p1", verified=False)]))
    assert result["changes"][0]["status"] == "blocked"

def test_missing_dependency_and_cycle_are_blocked():
    missing = planner.plan(payload([change("a", "p1", dependencies=["missing"])]))
    assert missing["changes"][0]["reason"] == "unknown_dependencies"
    cycle = planner.plan(payload([change("a", "p1", dependencies=["b"]), change("b", "p2", dependencies=["a"])]))
    assert all(x["reason"] == "dependency_cycle" for x in cycle["changes"])

def test_independent_path_overlap_is_conflict():
    result = planner.plan(payload([change("a", "p1", ["same.txt"]), change("b", "p2", ["same.txt"])]))
    assert all(x["status"] == "conflict" for x in result["changes"])

def test_dependency_order_allows_shared_path_to_be_sequenced():
    result = planner.plan(payload([change("b", "p2", ["same.txt"], ["a"]), change("a", "p1", ["same.txt"])]))
    assert result["proposed_order"] == ["a", "b"]

def test_unknown_direction_is_rejected():
    data = payload([])
    data["target"]["direction"] = "rewrite-history"
    try:
        planner.plan(data)
    except ValueError as exc:
        assert "direction" in str(exc)
    else:
        raise AssertionError("unsupported direction accepted")

def test_blocked_dependency_propagates_to_dependent_change():
    data = payload([
        change("a", "p1", verified=False),
        change("b", "p2", dependencies=["a"]),
    ])
    result = planner.plan(data)
    by_id = {item["change_id"]: item for item in result["changes"]}
    assert by_id["a"]["status"] == "blocked"
    assert by_id["b"]["status"] == "blocked"
    assert by_id["b"]["reason"] == "dependency_not_incorporable"


def test_rejects_non_array_target_patch_inventory():
    data = payload([change("a", "p1")])
    data["target_patch_ids"] = "not-an-array"
    try:
        planner.plan(data)
    except ValueError as exc:
        assert "target_patch_ids" in str(exc)
    else:
        raise AssertionError("string target patch inventory accepted")


def test_rejects_non_string_or_blank_dependencies():
    for dependencies in ([" "], [None], "a"):
        data = payload([change("a", "p1")])
        data["changes"][0]["dependencies"] = dependencies
        try:
            planner.plan(data)
        except ValueError as exc:
            assert "dependencies" in str(exc)
        else:
            raise AssertionError("malformed dependencies accepted")


def test_rejects_duplicate_dependencies():
    data = payload([change("a", "p1"), change("b", "p2", dependencies=["a", "a"])])
    try:
        planner.plan(data)
    except ValueError as exc:
        assert "duplicates" in str(exc)
    else:
        raise AssertionError("duplicate dependencies accepted")


def test_rejects_whitespace_only_paths():
    data = payload([change("a", "p1", paths=["   "])])
    try:
        planner.plan(data)
    except ValueError as exc:
        assert "paths" in str(exc)
    else:
        raise AssertionError("whitespace-only path accepted")
