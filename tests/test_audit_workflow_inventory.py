"""Tests for the read-only workflow inventory audit."""

import importlib.util
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "audit-workflow-inventory.py"
SPEC = importlib.util.spec_from_file_location("workflow_inventory_audit", SCRIPT)
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


def test_classification_reports_explicit_and_implicit_matches():
    groups = [("Build", ["build"]), ("Utility / On-Demand", ["manual"])]
    explicit = MODULE.classify("build.yml", groups)
    implicit = MODULE.classify("unknown.yml", groups)
    assert explicit["group"] == "Build"
    assert explicit["explicit"] is True
    assert implicit["group"] == MODULE.FALLBACK_GROUP
    assert implicit["explicit"] is False


def test_first_match_is_preserved_and_overlaps_are_visible():
    groups = [("Broad", ["deploy"]), ("Specific", ["critical-deploy"])]
    result = MODULE.classify("critical-deploy.yml", groups)
    assert result["group"] == "Broad"
    assert len(result["matched_patterns"]) == 2


def test_audit_counts_only_top_level_yaml_workflows(tmp_path):
    workflows = tmp_path / ".github" / "workflows"
    workflows.mkdir(parents=True)
    (workflows / "build.yml").write_text("name: Build\n")
    (workflows / "unknown.yaml").write_text("name: Unknown\n")
    (workflows / "README.md").write_text("not a workflow\n")
    (workflows / "nested").mkdir()
    groups = [("Build", ["build"])]
    report = MODULE.audit(workflows, groups)
    assert report["workflow_count"] == 2
    assert report["group_counts"] == {
        "Build": 1,
        MODULE.FALLBACK_GROUP: 1,
    }
    assert report["implicit_fallback_files"] == ["unknown.yaml"]


def test_missing_workflow_directory_is_empty(tmp_path):
    report = MODULE.audit(tmp_path / "missing", [("Build", ["build"])])
    assert report["workflow_count"] == 0
    assert report["implicit_fallback_count"] == 0


def test_load_groups_reads_generator_literal_without_importing_it(tmp_path):
    generator = tmp_path / "generator.py"
    generator.write_text(
        "GROUPS = [('Build', ['build']), ('Utility / On-Demand', ['manual'])]\n"
        "raise RuntimeError('must not execute')\n"
    )
    assert MODULE.load_groups(generator) == [
        ("Build", ["build"]),
        ("Utility / On-Demand", ["manual"]),
    ]
