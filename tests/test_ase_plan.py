from __future__ import annotations

import importlib.util
import json
from pathlib import Path
import subprocess
import sys


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts/ase-plan.py"


def load_planner():
    spec = importlib.util.spec_from_file_location("ase_plan", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def snapshot(**overrides):
    value = {
        "schema_version": 1,
        "request_id": "test-run-001",
        "mode": "plan",
        "observed_at": "2026-12-24T00:00:00Z",
        "source": {"provider": "github", "identity": "org/source", "revision": "a" * 40},
        "target": {"provider": "gitlab", "identity": "group/target", "revision": "b" * 40},
        "authority": "source",
        "complete": True,
        "objects": [
            {"object_id": "same", "source_present": True, "source_digest": "sha256:1",
             "target_present": True, "target_digest": "sha256:1"},
            {"object_id": "changed", "source_present": True, "source_digest": "sha256:2",
             "target_present": True, "target_digest": "sha256:3"},
            {"object_id": "new", "source_present": True, "source_digest": "sha256:4",
             "target_present": False},
            {"object_id": "target-only", "source_present": False,
             "target_present": True, "target_digest": "sha256:5"},
        ],
    }
    value.update(overrides)
    return value


def test_plan_is_deterministic_and_proposals_are_not_execution():
    planner = load_planner()
    first = planner.build_plan(snapshot())
    second = planner.build_plan(snapshot(objects=list(reversed(snapshot()["objects"]))))
    assert first == second
    assert first["execution_enabled"] is False
    assert first["proposed_operations"] == [
        {"object_id": "changed", "proposal": "would-copy-source-to-target"},
        {"object_id": "new", "proposal": "would-copy-source-to-target"},
    ]
    assert first["blockers"] == [
        {"object_id": "target-only", "reason": "source-creation-requires-target-authority"}
    ]


def test_incomplete_inventory_never_proposes_operations():
    planner = load_planner()
    result = planner.build_plan(snapshot(complete=False))
    assert result["proposed_operations"] == []
    assert result["blockers"]
    assert all(item["classification"] == "unknown" for item in result["classifications"])


def test_ambiguous_authority_blocks_all_non_identical_objects():
    planner = load_planner()
    result = planner.build_plan(snapshot(authority="none"))
    assert result["proposed_operations"] == []
    assert all(item["reason"] == "authority-not-declared" for item in result["blockers"])


def test_target_authority_reverses_direction_without_deletion_proposals():
    planner = load_planner()
    result = planner.build_plan(snapshot(authority="target"))
    assert result["proposed_operations"] == [
        {"object_id": "changed", "proposal": "would-copy-target-to-source"},
        {"object_id": "target-only", "proposal": "would-copy-target-to-source"},
    ]
    assert all("delete" not in item["proposal"] for item in result["proposed_operations"])


def test_observe_mode_classifies_but_never_proposes():
    planner = load_planner()
    result = planner.build_plan(snapshot(mode="observe"))
    assert result["classifications"]
    assert result["proposed_operations"] == []


def test_rejects_reconcile_mode_and_duplicate_object_ids():
    planner = load_planner()
    invalid_mode = snapshot(mode="reconcile")
    duplicate = snapshot(objects=[snapshot()["objects"][0], snapshot()["objects"][0]])
    for value in (invalid_mode, duplicate):
        try:
            planner.build_plan(value)
        except planner.SnapshotError:
            pass
        else:
            raise AssertionError("unsafe snapshot unexpectedly accepted")


def test_cli_emits_json_and_does_not_modify_input(tmp_path: Path):
    source = snapshot()
    path = tmp_path / "snapshot.json"
    original = json.dumps(source, sort_keys=True)
    path.write_text(original, encoding="utf-8")
    result = subprocess.run(
        [sys.executable, str(SCRIPT), "--input", str(path)],
        cwd=ROOT, capture_output=True, text=True, check=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    payload = json.loads(result.stdout)
    assert payload["execution_enabled"] is False
    assert path.read_text(encoding="utf-8") == original


def test_cli_fails_closed_on_invalid_json(tmp_path: Path):
    path = tmp_path / "invalid.json"
    path.write_text("{", encoding="utf-8")
    result = subprocess.run(
        [sys.executable, str(SCRIPT), "--input", str(path)],
        cwd=ROOT, capture_output=True, text=True, check=False,
    )
    assert result.returncode == 2
    assert "error" in json.loads(result.stdout)
