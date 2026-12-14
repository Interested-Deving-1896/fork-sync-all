import importlib.util
import json
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "agnostic_cross_project_planning.py"
SPEC = importlib.util.spec_from_file_location("cross_project_planning", SCRIPT)
planner = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(planner)


def snapshot():
    return {
        "schema": "agnostic-cross-project-plan/v1",
        "mode": "read-only",
        "execution_authorized": False,
        "assessed_at": "2026-12-12T20:00:00Z",
        "projects": [
            {"id": "kport", "repository": "Interested-Deving-1896/KPort", "depends_on": ["bdfs"], "required_contracts": ["polling-v1", "planning-v1"]},
            {"id": "fsa", "repository": "Interested-Deving-1896/fork-sync-all", "depends_on": [], "required_contracts": ["planning-v1"]},
            {"id": "bdfs", "repository": "Interested-Deving-1896/btrfs-dwarfs-framework", "depends_on": ["fsa"], "required_contracts": ["polling-v1"]},
        ],
        "contracts": [
            {"id": "polling-v1", "version": "1.0.0"},
            {"id": "planning-v1", "version": "1.0.0"},
        ],
        "evidence": [
            {"project_id": "fsa", "contract_id": "planning-v1", "status": "verified", "contract_version": "1.0.0", "revision": "abc123", "scope": "tests/contracts", "observed_at": "2026-12-12T19:00:00Z", "complete": True},
            {"project_id": "bdfs", "contract_id": "polling-v1", "status": "partial", "contract_version": "1.0.0", "revision": "def456", "scope": "tests/polling", "observed_at": "2026-12-12T19:30:00Z", "complete": False},
        ],
    }


def test_plan_orders_dependencies_and_preserves_gaps():
    result = planner.build_plan(snapshot())
    assert result["project_order"] == ["fsa", "bdfs", "kport"]
    assert result["summary"] == {"projects": 3, "contracts": 2, "required_checks": 4, "conformant_checks": 1, "outstanding_checks": 3}
    assert result["work_items"][0]["status"] == "conformant"
    assert result["work_items"][1]["blocking_contracts"] == ["polling-v1"]
    assert result["execution_authorized"] is False
    assert result["provider_access"] is False


def test_output_is_deterministic():
    data = snapshot()
    assert planner.build_plan(data) == planner.build_plan(data)


@pytest.mark.parametrize("mutation, message", [
    (lambda x: x.update(mode="write"), "mode must be read-only"),
    (lambda x: x.update(execution_authorized=True), "execution_authorized must be false"),
    (lambda x: x["projects"].append(x["projects"][0]), "duplicate project id"),
    (lambda x: x["projects"][0].update(depends_on=["absent"]), "unknown dependency"),
    (lambda x: x["projects"][1].update(depends_on=["bdfs"]), "dependency graph contains a cycle"),
    (lambda x: x["evidence"][0].update(contract_version="9.9.9"), "contract-version mismatch"),
    (lambda x: x["evidence"][0].update(observed_at="2026-12-13T00:00:00Z"), "not temporally"),
])
def test_fails_closed(mutation, message):
    data = snapshot()
    mutation(data)
    with pytest.raises(planner.PlanError, match=message):
        planner.build_plan(data)


def test_missing_evidence_is_not_conformance():
    data = snapshot()
    data["evidence"] = []
    result = planner.build_plan(data)
    assert result["summary"]["conformant_checks"] == 0
    assert result["summary"]["outstanding_checks"] == 4


def test_unknown_evidence_status_rejected():
    data = snapshot()
    data["evidence"][0]["status"] = "looks-good"
    with pytest.raises(planner.PlanError, match="unsupported evidence status"):
        planner.build_plan(data)

def test_cli_reads_snapshot_and_writes_machine_readable_plan(tmp_path, capsys):
    source = tmp_path / "snapshot.json"
    destination = tmp_path / "plan.json"
    source.write_text(json.dumps(snapshot()), encoding="utf-8")

    assert planner.main([str(source), "--output", str(destination)]) == 0
    assert capsys.readouterr().out == ""
    result = json.loads(destination.read_text(encoding="utf-8"))
    assert result["schema"] == "agnostic-cross-project-plan-result/v1"
    assert result["project_order"] == ["fsa", "bdfs", "kport"]
    assert result["execution_authorized"] is False
    assert result["provider_access"] is False
    assert result["repository_mutations"] is False
    assert result["workflow_dispatch"] is False
    assert result["merge_or_mirror"] is False


def test_cli_rejects_invalid_snapshot_without_emitting_plan(tmp_path, capsys):
    source = tmp_path / "invalid.json"
    source.write_text(json.dumps({**snapshot(), "mode": "write"}), encoding="utf-8")

    assert planner.main([str(source)]) == 2
    captured = capsys.readouterr()
    assert captured.out == ""
    assert "planning-error: mode must be read-only" in captured.err

