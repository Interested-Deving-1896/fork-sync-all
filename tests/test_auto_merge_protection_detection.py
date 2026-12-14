"""Regression tests for disabled automatic PR merge paths."""

from pathlib import Path
import subprocess


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "auto-merge-prs.sh"
WORKFLOW = ROOT / ".github" / "workflows" / "auto-merge-prs.yml"


def test_auto_merge_script_is_a_noop_compatibility_entrypoint():
    source = SCRIPT.read_text(encoding="utf-8")
    assert "disabled" in source.lower()
    assert "no provider API requests were made" in source
    for forbidden in (
        "gh pr merge",
        "gh api",
        "curl ",
        "SYNC_TOKEN",
        "GH_TOKEN",
        "scripts/includes/gh-api.sh",
    ):
        assert forbidden not in source


def test_auto_merge_workflow_is_manual_only_and_read_only():
    workflow = WORKFLOW.read_text(encoding="utf-8")
    assert "workflow_dispatch:" in workflow
    assert "workflow_run:" not in workflow
    assert "schedule:" not in workflow
    assert "contents: read" in workflow
    assert "pull-requests: read" in workflow
    for forbidden in (
        "contents: write",
        "pull-requests: write",
        "SYNC_TOKEN",
        "GH_TOKEN",
        "secrets.",
        "actions/checkout",
        "scripts/auto-merge-prs.sh",
        "gh pr merge",
    ):
        assert forbidden not in workflow


def test_auto_merge_script_has_valid_bash_syntax():
    result = subprocess.run(
        ["bash", "-n", str(SCRIPT)],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr


def test_disabled_script_runs_without_credentials_or_side_effects():
    result = subprocess.run(
        ["bash", str(SCRIPT)],
        capture_output=True,
        text=True,
        check=False,
        env={},
    )
    assert result.returncode == 0, result.stderr
    assert "disabled" in result.stderr.lower()
