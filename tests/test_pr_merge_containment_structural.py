"""Structural regression tests for disabled PR automation and merge writers."""

from pathlib import Path
import os
import subprocess

import yaml

ROOT = Path(__file__).resolve().parents[1]


def read(path: str) -> str:
    return (ROOT / path).read_text(encoding="utf-8")


def workflow(path: str) -> dict:
    # BaseLoader preserves GitHub's "on" key as a string across YAML versions.
    return yaml.load(read(path), Loader=yaml.BaseLoader)


def test_pr_event_intake_is_read_only_and_does_not_execute_pr_code():
    data = workflow(".github/workflows/pr-automation.yml")
    assert set(data["on"]) == {"pull_request"}
    assert set(data["permissions"].values()) == {"read"}
    assert set(data["jobs"]) == {"intake"}
    for job in data["jobs"].values():
        for step in job["steps"]:
            assert "uses" not in step
            assert "SYNC_TOKEN" not in str(step)
            assert "GH_TOKEN" not in str(step)
            assert "secrets." not in str(step)
            assert "scripts/" not in step.get("run", "")
    intake = data["jobs"]["intake"]["steps"][0]
    assert "untrusted" in intake["name"].lower()
    assert "PR_HEAD_SHA" in intake["env"]
    assert "PR_BASE_SHA" in intake["env"]


def test_legacy_pr_automation_script_is_disabled_and_credential_free():
    script = read("scripts/pr-automation.sh")
    assert "disabled" in script.lower()
    assert "no API requests" in script
    for forbidden in ("curl ", "gh api", "SYNC_TOKEN", "GH_TOKEN", "enablePullRequestAutoMerge"):
        assert forbidden not in script


def test_disabled_workflows_are_manual_read_only_and_have_no_writer_steps():
    for path in (
        ".github/workflows/auto-merge-prs.yml",
        ".github/workflows/merge-ready-prs.yml",
    ):
        data = workflow(path)
        assert set(data["on"]) == {"workflow_dispatch"}
        assert data["permissions"]["contents"] == "read"
        assert data["permissions"]["pull-requests"] == "read"
        assert set(data["jobs"]) == {"disabled"}
        for job in data["jobs"].values():
            for step in job["steps"]:
                assert "uses" not in step
                assert "env" not in step
                run = step.get("run", "")
                for forbidden in ("scripts/", "curl ", "gh api", "secrets.", "SYNC_TOKEN", "GH_TOKEN"):
                    assert forbidden not in run


def test_vouch_and_labeler_pull_request_workflows_are_read_only():
    for path in (
        ".github/workflows/vouch-check-pr.yml",
        ".github/workflows/labeler.yml",
    ):
        data = workflow(path)
        assert set(data["on"]) == {"pull_request"}
        assert set(data["permissions"].values()) == {"read"}
        assert len(data["jobs"]) == 1
        for job in data["jobs"].values():
            for step in job["steps"]:
                assert "uses" not in step
                step_text = str(step)
                for forbidden in ("secrets.", "SYNC_TOKEN", "GH_TOKEN", "GITHUB_TOKEN", "pull_request_target"):
                    assert forbidden not in step_text
    vouch = workflow(".github/workflows/vouch-check-pr.yml")
    assert set(vouch["jobs"]) == {"intake"}
    assert "untrusted" in vouch["jobs"]["intake"]["steps"][0]["name"].lower()
    labeler = workflow(".github/workflows/labeler.yml")
    assert set(labeler["jobs"]) == {"disabled"}


def test_pre_flush_merge_step_is_only_a_disabled_local_command():
    data = workflow(".github/workflows/pre-flush-prep.yml")
    assert data["permissions"]["pull-requests"] == "read"
    steps = [
        step for step in data["jobs"]["prep"]["steps"]
        if step.get("name") == "Step 2: Merge ready PRs into main"
    ]
    assert len(steps) == 1
    step = steps[0]
    assert step.get("run") == "bash scripts/pre-flush-prep.sh merge_ready_prs"
    assert "uses" not in step
    assert "env" not in step


def test_pre_flush_merge_function_has_no_provider_writer():
    script = read("scripts/pre-flush-prep.sh")
    start = script.index("cmd_merge_ready_prs()")
    end = script.index("# ── quota_gate", start)
    function = script[start:end]
    assert "disabled" in function.lower()
    for forbidden in ("gh_put", "gh_post", "curl ", "/pulls/", "enablePullRequestAutoMerge"):
        assert forbidden not in function


def test_all_other_direct_pr_merge_writers_are_removed():
    upstream = read("scripts/upstream-prs.sh")
    assert "enablePullRequestAutoMerge" not in upstream
    assert "enable_auto_merge()" not in upstream

    fork_sync = read("scripts/sync-fsa-forks.sh")
    assert "/pulls/${pr_num}/merge" not in fork_sync
    assert "AUTO-MERGED" not in fork_sync

    mirror = read("scripts/mirror-orgs.sh")
    assert "/pulls/${pr_number}/merge" not in mirror
    start = mirror.index("sync_readme_via_pr()")
    function = mirror[start:]
    assert "automatic merge disabled" in function
    assert "merge_method" not in function


def test_disabled_compatibility_scripts_run_without_credentials():
    for path in (
        "scripts/pr-automation.sh",
        "scripts/auto-merge-prs.sh",
        "scripts/merge-ready-prs.sh",
    ):
        result = subprocess.run(
            ["bash", str(ROOT / path)],
            capture_output=True,
            text=True,
            check=False,
            env={},
        )
        assert result.returncode == 0, (path, result.stderr)
        assert "disabled" in result.stdout.lower() + result.stderr.lower()
        assert "curl" not in result.stderr.lower()


def test_changed_shell_scripts_have_valid_syntax():
    for path in (
        "scripts/pr-automation.sh",
        "scripts/auto-merge-prs.sh",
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
