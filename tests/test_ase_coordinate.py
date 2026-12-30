from __future__ import annotations

import importlib.util
import json
from pathlib import Path
import subprocess
import sys


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts/ase-coordinate.py"


def load_coordinator():
    spec = importlib.util.spec_from_file_location("ase_coordinate", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def plan(request_id: str, *, complete: bool = True):
    return {
        "schema_version": 1,
        "request_id": request_id,
        "mode": "plan",
        "source_revision": "source-rev-1",
        "target_revision": "target-rev-1",
        "complete": complete,
        "execution_enabled": False,
        "classifications": [{"object_id": "item-a", "classification": "divergent"}],
        "proposed_operations": ([{"object_id": "item-a", "proposal": "would-copy-source-to-target"}] if complete else []),
        "blockers": [] if complete else [{"object_id": "item-a", "reason": "incomplete-inventory"}],
        "summary": {"objects": 1, "proposals": 1 if complete else 0, "blocked": 0 if complete else 1},
    }


def record(engine_id: str, request_id: str, *, complete: bool = True):
    return {"engine_id": engine_id, "plan": plan(request_id, complete=complete)}


def test_coordinate_is_deterministic_and_keeps_engine_provenance():
    coordinator = load_coordinator()
    inputs = [record("z-engine", "z-1"), record("a-engine", "a-1")]
    first = coordinator.coordinate("coord-1", inputs)
    second = coordinator.coordinate("coord-1", list(reversed(inputs)))
    assert first == second
    assert first["execution_enabled"] is False
    assert [item["engine_id"] for item in first["engine_plans"]] == ["a-engine", "z-engine"]
    assert [item["engine_id"] for item in first["proposed_operations"]] == ["a-engine", "z-engine"]


def test_incomplete_engine_is_reported_without_being_dropped():
    coordinator = load_coordinator()
    result = coordinator.coordinate("coord-2", [record("engine-a", "a-1", complete=False)])
    assert result["summary"]["incomplete_engines"] == 1
    assert result["blockers"] == [
        {"engine_id": "engine-a", "object_id": "item-a", "reason": "incomplete-inventory"}
    ]


def test_rejects_executable_or_unsupported_engine_plans():
    coordinator = load_coordinator()
    executable = record("engine-a", "a-1")
    executable["plan"]["execution_enabled"] = True
    unsupported = record("engine-b", "b-1")
    unsupported["plan"]["mode"] = "reconcile"
    for item in (executable, unsupported):
        try:
            coordinator.coordinate("coord-3", [item])
        except coordinator.CoordinationError:
            pass
        else:
            raise AssertionError("unsafe plan unexpectedly accepted")


def test_rejects_duplicate_engine_ids_and_empty_input():
    coordinator = load_coordinator()
    for records in (
        [record("engine-a", "a-1"), record("engine-a", "a-2")],
        [],
    ):
        try:
            coordinator.coordinate("coord-4", records)
        except coordinator.CoordinationError:
            pass
        else:
            raise AssertionError("invalid coordination input unexpectedly accepted")


def test_cli_emits_non_executable_json(tmp_path: Path):
    path = tmp_path / "engine-plan.json"
    path.write_text(json.dumps(record("engine-a", "a-1")), encoding="utf-8")
    result = subprocess.run(
        [sys.executable, str(SCRIPT), "--coordination-id", "cli-run", "--plan", str(path)],
        cwd=ROOT, capture_output=True, text=True, check=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    payload = json.loads(result.stdout)
    assert payload["execution_enabled"] is False
    assert payload["summary"]["engines"] == 1



def test_rejects_malformed_mode_and_proposals_from_incomplete_plan():
    coordinator = load_coordinator()
    malformed_mode = record("engine-a", "a-1")
    malformed_mode["plan"]["mode"] = ["plan"]
    incomplete_with_proposal = record("engine-b", "b-1", complete=False)
    # Keep the fixture itself valid; explicitly corrupt this case to exercise
    # the coordinator's fail-closed validation of incomplete proposals.
    incomplete_with_proposal["plan"]["proposed_operations"] = [
        {"object_id": "item-a", "proposal": "must-be-rejected"}
    ]
    for item in (malformed_mode, incomplete_with_proposal):
        try:
            coordinator.coordinate("coord-5", [item])
        except coordinator.CoordinationError:
            pass
        else:
            raise AssertionError("malformed or incomplete plan unexpectedly accepted")


def test_rejects_attempt_to_override_engine_provenance():
    coordinator = load_coordinator()
    item = record("engine-a", "a-1")
    item["plan"]["classifications"][0]["engine_id"] = "spoofed-engine"
    try:
        coordinator.coordinate("coord-6", [item])
    except coordinator.CoordinationError:
        pass
    else:
        raise AssertionError("spoofed engine provenance unexpectedly accepted")
