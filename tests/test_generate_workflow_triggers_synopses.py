"""Regression tests for workflow-trigger synopsis source precedence."""

import importlib.util
import re
from pathlib import Path


SCRIPT = (
    Path(__file__).resolve().parents[1]
    / "scripts"
    / "generate-workflow-triggers-doc.py"
)
SPEC = importlib.util.spec_from_file_location("workflow_triggers_generator", SCRIPT)
GENERATOR = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(GENERATOR)


def test_github_only_reason_fills_missing_synopsis(tmp_path):
    workflows = tmp_path / ".github" / "workflows"
    workflows.mkdir(parents=True)
    (workflows / "vendor-containment.yml").write_text(
        "name: Vendor Containment\non:\n  pull_request:\n"
    )

    config = tmp_path / "config"
    config.mkdir()
    (config / "workflow-quota-costs.yml").write_text(
        "workflows: []\n"
    )
    (config / "workflow-sync.yml").write_text(
        "github_only:\n"
        "  - workflow_file: vendor-containment.yml\n"
        "    reason: Runs vendor containment regression tests.\n"
    )

    assert GENERATOR.load_synopses(str(tmp_path)) == {
        "Vendor Containment": "Runs vendor containment regression tests."
    }


def test_primary_cost_synopsis_takes_precedence_over_fallback(tmp_path):
    workflows = tmp_path / ".github" / "workflows"
    workflows.mkdir(parents=True)
    (workflows / "vendor-containment.yml").write_text(
        "name: Vendor Containment\non:\n  pull_request:\n"
    )

    config = tmp_path / "config"
    config.mkdir()
    (config / "workflow-quota-costs.yml").write_text(
        "workflows:\n"
        "  - name: Vendor Containment\n"
        "    synopsis: Canonical workflow synopsis.\n"
    )
    (config / "workflow-sync.yml").write_text(
        "github_only:\n"
        "  - workflow_file: vendor-containment.yml\n"
        "    reason: Fallback synopsis.\n"
    )

    assert GENERATOR.load_synopses(str(tmp_path)) == {
        "Vendor Containment": "Canonical workflow synopsis."
    }


def test_every_repository_workflow_has_an_explicit_functional_group():
    workflow_dir = SCRIPT.parents[1] / ".github" / "workflows"
    workflow_files = sorted(
        path.name
        for pattern in ("*.yml", "*.yaml")
        for path in workflow_dir.glob(pattern)
    )

    assert workflow_files, "expected the repository workflow inventory to be non-empty"
    groups = {name for name, _patterns in GENERATOR.GROUPS}
    for filename in workflow_files:
        assert GENERATOR.assign_group(filename) in groups


def test_unknown_workflow_fails_closed_instead_of_becoming_utility():
    import pytest

    with pytest.raises(ValueError, match="no explicit functional-group classification"):
        GENERATOR.assign_group("new-engine-without-registration.yml")


def test_readme_group_counts_use_the_same_classifier(tmp_path):
    readme = tmp_path / "README.md"
    readme.write_text(
        "<!-- FSA-GROUPS-START -->\nold\n<!-- FSA-GROUPS-END -->\n"
    )
    workflows = [
        {"file": "agent-budget-governor.yml"},
        {"file": "mirror-readme-audit.yml"},
        {"file": "vouch-onboard.yml"},
    ]

    assert GENERATOR.update_readme_groups(str(tmp_path), workflows, "2026-12-27")
    rendered = readme.read_text()
    assert "3 workflows across" in rendered
    for group in ("AI & Cost Tracking", "Mirror Chain", "PR Governance & Trust"):
        assert re.search(
            rf"\\| \\[{re.escape(group)}\\]\\([^)]*\\) \\| 1 \\|",
            rendered,
        ), f"expected one workflow in {group}"
