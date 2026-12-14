"""Regression tests for repository-wide PR merge containment."""

from pathlib import Path
import os
import subprocess


ROOT = Path(__file__).resolve().parents[1]


def read(path: str) -> str:
    return (ROOT / path).read_text(encoding="utf-8")


def test_merge_ready_script_is_credential_free_noop():
    script = read("scripts/merge-ready-prs.sh")
    assert "disabled" in script.lower()
    assert "no provider API requests were made" in script
    for forbidden in ("pulls/", "gh api", "curl ", "GH_TOKEN", "GITHUB_TOKEN"):
        assert forbidden not in script


def test_pre_flush_merge_command_is_disabled():
    script = read("scripts/pre-flush-prep.sh")
    start = script.index("cmd_merge_ready_prs()")
    end = script.index("# ── quota_gate", start)
    merge_command = script[start:end]
    assert "disabled" in merge_command.lower()
    assert "/pulls/" not in merge_command
    assert "gh_put" not in merge_command


def test_upstream_prs_never_enable_native_auto_merge():
    script = read("scripts/upstream-prs.sh")
    assert "enablePullRequestAutoMerge" not in script
    assert "enable_auto_merge" not in script
    assert "automatic merge is disabled" in script


def test_fsa_fork_sync_never_merges_created_prs():
    script = read("scripts/sync-fsa-forks.sh")
    assert "/pulls/${pr_num}/merge" not in script
    assert "AUTO-MERGED" not in script
    assert "automatic PR merging is disabled" in script


def test_mirror_readme_fallback_pr_is_left_open():
    script = read("scripts/mirror-orgs.sh")
    assert "/pulls/${pr_number}/merge" not in script
    assert "automatic merge disabled" in script


def test_merge_ready_workflow_is_read_only_and_inert():
    workflow = read(".github/workflows/merge-ready-prs.yml")
    assert "workflow_dispatch:" in workflow
    assert "contents: read" in workflow
    assert "pull-requests: read" in workflow
    for forbidden in ("contents: write", "pull-requests: write", "secrets.", "actions/checkout", "SYNC_TOKEN"):
        assert forbidden not in workflow


def test_pre_flush_workflow_does_not_grant_pull_request_write():
    workflow = read(".github/workflows/pre-flush-prep.yml")
    assert "pull-requests: write" not in workflow


def test_disabled_merge_ready_script_runs_without_credentials():
    result = subprocess.run(
        ["bash", str(ROOT / "scripts/merge-ready-prs.sh")],
        capture_output=True,
        text=True,
        check=False,
        env={},
    )
    assert result.returncode == 0, result.stderr
    assert "disabled" in result.stderr.lower()
    assert "no provider api requests were made" in result.stderr.lower()


def test_changed_shell_scripts_have_valid_syntax():
    for path in (
        "scripts/merge-ready-prs.sh",
        "scripts/pre-flush-prep.sh",
        "scripts/upstream-prs.sh",
        "scripts/sync-fsa-forks.sh",
        "scripts/mirror-orgs.sh",
    ):
        result = subprocess.run(
            ["bash", "-n", str(ROOT / path)],
            capture_output=True,
            text=True,
            check=False,
            env=os.environ.copy(),
        )
        assert result.returncode == 0, f"{path}: {result.stderr}"
