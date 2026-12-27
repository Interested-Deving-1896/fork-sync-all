"""Regression tests for configurable merge/rebase PR branch updates."""

from __future__ import annotations

import os
from pathlib import Path
import subprocess


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "rebase-prs.sh"
WORKFLOW = ROOT / ".github" / "workflows" / "rebase-prs.yml"


def test_branch_update_script_has_valid_bash_syntax() -> None:
    result = subprocess.run(
        ["bash", "-n", str(SCRIPT)],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr


def test_invalid_update_method_fails_before_network_access() -> None:
    env = os.environ.copy()
    env.update(
        {
            "GH_TOKEN": "test-token",
            "REPO": "owner/repo",
            "UPDATE_METHOD": "fast-forward",
        }
    )
    result = subprocess.run(
        ["bash", str(SCRIPT)],
        env=env,
        capture_output=True,
        text=True,
        timeout=10,
        check=False,
    )
    assert result.returncode == 2
    assert "UPDATE_METHOD must be 'merge' or 'rebase'" in result.stderr


def test_rebase_uses_supported_github_cli_mode_and_merge_uses_head_guard() -> None:
    script = SCRIPT.read_text(encoding="utf-8")
    assert 'gh pr update-branch "$number" --rebase --repo "$REPO"' in script
    assert '"expected_head_sha": os.environ["EXPECTED_HEAD_SHA"]' in script
    assert '"update_method": os.environ["UPDATE_METHOD"]' not in script


def test_manual_workflow_exposes_merge_and_rebase_choices() -> None:
    workflow = WORKFLOW.read_text(encoding="utf-8")
    assert "update_method:" in workflow
    assert "type: choice" in workflow
    assert "default: merge" in workflow
    assert "          - merge\n          - rebase" in workflow
    assert "vars.BRANCH_UPDATE_METHOD" in workflow


from scripts.branch_freshness import classify_compare

BASE = "a" * 40
HEAD = "b" * 40

def compare(status: str, ahead: int, behind: int) -> dict:
    return {"status": status, "ahead_by": ahead, "behind_by": behind,
            "base_commit": {"sha": BASE}, "head_commit": {"sha": HEAD}, "too_large": False}

def test_clean_but_behind_is_not_current() -> None:
    assert classify_compare(compare("diverged", 3, 2), BASE, HEAD) == "behind"

def test_genuinely_current_compare_is_current() -> None:
    assert classify_compare(compare("ahead", 3, 0), BASE, HEAD) == "current"
    assert classify_compare(compare("identical", 0, 0), BASE, HEAD) == "current"

def test_behind_only_compare_is_behind() -> None:
    assert classify_compare(compare("behind", 0, 4), BASE, HEAD) == "behind"

def test_diverged_compare_is_behind() -> None:
    assert classify_compare(compare("diverged", 4, 1), BASE, HEAD) == "behind"

def test_truncated_or_missing_compare_evidence_fails_closed() -> None:
    import pytest
    payload = compare("behind", 0, 2)
    payload["too_large"] = True
    with pytest.raises(ValueError):
        classify_compare(payload, BASE, HEAD)
    with pytest.raises(ValueError):
        classify_compare({}, BASE, HEAD)

def test_compare_sha_drift_fails_closed() -> None:
    import pytest
    payload = compare("behind", 0, 2)
    payload["base_commit"]["sha"] = "c" * 40
    with pytest.raises(ValueError):
        classify_compare(payload, BASE, HEAD)

def test_inconsistent_counts_and_status_fail_closed() -> None:
    import pytest
    with pytest.raises(ValueError):
        classify_compare(compare("ahead", 1, 1), BASE, HEAD)
    with pytest.raises(ValueError):
        classify_compare(compare("behind", 0, 0), BASE, HEAD)

def test_invalid_expected_sha_fails_closed() -> None:
    import pytest
    with pytest.raises(ValueError):
        classify_compare(compare("behind", 0, 1), "not-a-sha", HEAD)
def test_base_sha_extraction_uses_single_shell_continuation() -> None:
    script = SCRIPT.read_text(encoding="utf-8")
    line = next(line for line in script.splitlines() if 'base_sha=$(echo "$pr_detail"' in line)
    assert line.endswith("\\\\") is False
    assert line.endswith("\\")
