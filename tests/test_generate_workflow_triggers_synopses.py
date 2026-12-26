"""Regression tests for workflow-trigger synopsis source precedence."""

import importlib.util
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


def test_parse_workflow_documents_pull_request_target_sequence(tmp_path):
    workflow = tmp_path / "labeler.yml"
    workflow.write_text("name: PR Labeler\\non:\\n  - pull_request_target\\n")
    parsed = GENERATOR.parse_workflow(str(workflow))
    assert parsed["name"] == "PR Labeler"
    assert parsed["pr"] is False
    assert parsed["pr_target"] is True
    assert GENERATOR.md_also_triggers(parsed) == "pull_request_target"
    rendered = GENERATOR.generate_txt({"PR Governance & Trust": [parsed]}, [parsed], "2026-12-26")
    assert "pull_request_target" in rendered


def test_parse_workflow_documents_pull_request_target_mapping(tmp_path):
    workflow = tmp_path / "labeler.yml"
    workflow.write_text("name: PR Labeler\\non:\\n  pull_request_target:\\n    types: [opened, synchronize]\\n")
    parsed = GENERATOR.parse_workflow(str(workflow))
    assert parsed["pr_target"] is True
    assert GENERATOR.md_also_triggers(parsed) == "pull_request_target"
