"""Tests for the read-only workflow job inventory."""
from __future__ import annotations

import importlib.util
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location(
    "runner_workflow_inventory", ROOT / "scripts" / "runner-workflow-inventory.py"
)
module = importlib.util.module_from_spec(SPEC)
assert SPEC and SPEC.loader
SPEC.loader.exec_module(module)


def test_inventory_captures_runner_security_and_reusable_workflow(tmp_path):
    workflow_dir = tmp_path / ".github" / "workflows"
    workflow_dir.mkdir(parents=True)
    document = {
        "name": "fixture",
        "on": {"push": None},
        "permissions": {"contents": "read"},
        "jobs": {
            "build": {
                "runs-on": ["self-hosted", "linux", "x64"],
                "if": "github.ref == 'refs/heads/main'",
                "environment": "staging",
                "permissions": {"contents": "read"},
                "timeout-minutes": 30,
                "strategy": {"matrix": {"python": ["3.11", "3.12"], "os": ["ubuntu", "debian"]}},
                "steps": [{"uses": "actions/checkout@v4"}],
            },
            "reuse": {"uses": "./.github/workflows/reusable.yml"},
        },
    }
    (workflow_dir / "fixture.yml").write_text(yaml.safe_dump(document), encoding="utf-8")

    result = module.inventory(tmp_path)

    assert result["workflow_file_count"] == 1
    assert result["job_definition_count"] == 2
    build = result["workflows"][0]["jobs"][0]
    assert build["runs_on"] == ["self-hosted", "linux", "x64"]
    assert build["environment"] == "staging"
    assert build["strategy_matrix"]["base_combinations"] == 4
    assert build["classification"] == "unassigned"
    assert result["live_runner_capacity_inferred"] is False


def test_invalid_yaml_is_reported_without_fabricating_jobs(tmp_path):
    workflow_dir = tmp_path / ".github" / "workflows"
    workflow_dir.mkdir(parents=True)
    (workflow_dir / "broken.yml").write_text("jobs: [\n", encoding="utf-8")

    result = module.inventory(tmp_path)

    assert result["workflow_file_count"] == 1
    assert result["parsed_workflow_file_count"] == 0
    assert result["job_definition_count"] == 0
    assert len(result["errors"]) == 1
