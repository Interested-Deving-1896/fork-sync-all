from __future__ import annotations

import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location(
    "generate_workflow_triggers_doc",
    ROOT / "scripts" / "generate-workflow-triggers-doc.py",
)
assert SPEC and SPEC.loader
GENERATOR = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(GENERATOR)


def test_every_checked_in_workflow_has_an_explicit_functional_group():
    workflow_dir = ROOT / ".github" / "workflows"
    workflows = sorted(
        path.name
        for pattern in ("*.yml", "*.yaml")
        for path in workflow_dir.glob(pattern)
    )
    assert workflows, "expected checked-in GitHub Actions workflows"
    unclassified = []
    for filename in workflows:
        try:
            GENERATOR.assign_group(filename)
        except ValueError:
            unclassified.append(filename)
    assert not unclassified, (
        "Every workflow must have an explicit GROUPS entry: "
        + ", ".join(unclassified)
    )


def test_new_unregistered_workflow_fails_closed_instead_of_becoming_utility():
    try:
        GENERATOR.assign_group("new-engine-without-workflow-group.yml")
    except ValueError as exc:
        assert "Unclassified workflow" in str(exc)
        assert "explicit GROUPS pattern" in str(exc)
    else:
        raise AssertionError("unregistered workflow silently received a group")


def test_engine_and_control_workflows_have_explicit_groups():
    expected = {
        "workflow-completion-router.yml": "Workflow & Engine Management",
        "readme-subsystem.yml": "README Management",
        "readme-subsystem-status.yml": "README Management",
        "readme-updater-validation.yml": "README Management",
        "agent-budget-governor.yml": "AI & Cost Tracking",
        "dependency-risk-audit.yml": "Security & Compliance",
        "submodule-directory-audit.yml": "Maintenance & Housekeeping",
    }
    for filename, group in expected.items():
        assert GENERATOR.assign_group(filename) == group
