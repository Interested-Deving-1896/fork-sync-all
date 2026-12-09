"""Regression tests for explicit workflow classification and generated group totals."""

import importlib.util
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "generate-workflow-triggers-doc.py"
SPEC = importlib.util.spec_from_file_location("workflow_trigger_generator", SCRIPT)
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


def test_unmatched_workflow_is_not_silently_classified_as_utility():
    assert MODULE.assign_group("unknown-new-engine.yml") == "Unclassified / Needs Owner Review"


def test_first_match_order_remains_unchanged():
    assert MODULE.assign_group("build-arm64.yml") == "Build & Release"


def test_readme_group_totals_count_each_workflow_once(tmp_path, monkeypatch):
    monkeypatch.setattr(
        MODULE,
        "GROUPS",
        [
            ("Build", ["build"]),
            ("Utility / On-Demand", ["manual"]),
            ("Unclassified / Needs Owner Review", []),
        ],
    )
    monkeypatch.setattr(
        MODULE,
        "GROUP_DESCRIPTIONS",
        {
            "Build": "Build workflows",
            "Utility / On-Demand": "Manual workflows",
            "Unclassified / Needs Owner Review": "Awaiting owner review",
        },
    )
    readme = tmp_path / "README.md"
    readme.write_text(
        "<!-- FSA-GROUPS-START -->\nold content\n<!-- FSA-GROUPS-END -->\n",
        encoding="utf-8",
    )
    workflows = [
        {"file": "build.yml", "name": "Build"},
        {"file": "build-arm64.yml", "name": "Build ARM64"},
        {"file": "new-engine.yml", "name": "New Engine"},
    ]

    assert MODULE.update_readme_groups(str(tmp_path), workflows, "2026-12-09")
    output = readme.read_text(encoding="utf-8")
    assert "3 workflows across 2 functional groups; 1 unclassified" in output
    assert "| [Build]" in output and "| 2 |" in output
    assert "| [Unclassified / Needs Owner Review]" in output
    assert "| 1 | Awaiting owner review |" in output
