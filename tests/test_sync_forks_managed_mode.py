"""Regression coverage for managed/autonomous Sync All Forks routing."""

import os
import subprocess
from pathlib import Path

import yaml


ROOT = Path(__file__).resolve().parents[1]


def test_sync_forks_skips_managed_consumers_before_runner_assignment() -> None:
    workflow = (ROOT / ".github/workflows/sync-forks.yml").read_text()

    assert "github.repository == 'Interested-Deving-1896/fork-sync-all'" in workflow
    assert "vars.FSA_MANAGED != 'true'" in workflow
    assert "if fsa_should_run_control_plane; then" in workflow
    assert "if: steps.fsa.outputs.enabled == 'true'" in workflow


def test_legacy_quota_monitor_schedule_is_replaced_with_managed_fallback() -> None:
    workflow = (ROOT / ".github/workflows/quota-monitor.yml").read_text()

    assert "schedule:" not in workflow
    assert "vars.FSA_MANAGED != 'true'" in workflow
    assert "if fsa_should_run_control_plane; then" in workflow
    assert "if: steps.fsa.outputs.enabled == 'true'" in workflow


def test_sync_fsa_forks_uses_the_configured_sync_token() -> None:
    workflow_text = (ROOT / ".github/workflows/sync-fsa-forks.yml").read_text()
    script_text = (ROOT / "scripts/sync-fsa-forks.sh").read_text()

    assert "secrets.GH_TOKEN" not in workflow_text
    assert workflow_text.count("GH_TOKEN: ${{ secrets.SYNC_TOKEN }}") == 2
    assert 'GH_API="${GH_API:-https://api.github.com}"' in script_text


def test_queue_manager_skips_managed_consumers_before_runner_assignment() -> None:
    workflow = yaml.safe_load(
        (ROOT / ".github/workflows/queue-manager.yml").read_text()
    )
    condition = workflow["jobs"]["manage"]["if"]

    assert "github.repository == 'Interested-Deving-1896/fork-sync-all'" in condition
    assert "vars.FSA_MANAGED != 'true'" in condition
    assert "github.event_name == 'schedule'" in condition


def test_quota_reserve_skips_managed_consumers_before_runner_assignment() -> None:
    workflow = yaml.safe_load(
        (ROOT / ".github/workflows/quota-reserve.yml").read_text()
    )
    condition = workflow["jobs"]["reserve"]["if"]

    assert "github.repository == 'Interested-Deving-1896/fork-sync-all'" in condition
    assert "vars.FSA_MANAGED != 'true'" in condition


def test_autonomous_fallback_bundle_is_managed_for_consumer_profiles() -> None:
    manifest = yaml.safe_load(
        (ROOT / "config/template-manifest.yml").read_text()
    )
    required = {
        ".github/workflows/sync-forks.yml",
        ".github/workflows/quota-monitor.yml",
        "scripts/sync-all-forks.sh",
        "scripts/quota-monitor.sh",
        "scripts/includes/fsa-mode.sh",
        "scripts/includes/gh-api.sh",
        "scripts/includes/quota-snapshot.sh",
        "scripts/includes/quota-instrument.sh",
    }

    for profile_name in ("infra-core", "upstream-sync"):
        profile = manifest["profiles"][profile_name]
        assert required <= set(profile["include"])
        assert ".github/workflows/sync-forks.yml" in profile["force_update"]
        assert ".github/workflows/quota-monitor.yml" in profile["force_update"]
        assert ".github/workflows/queue-manager.yml" in profile["force_update"]
        assert ".github/workflows/quota-reserve.yml" in profile["force_update"]
        assert "scripts/includes/fsa-mode.sh" in profile["force_update"]


def test_template_sync_honors_narrow_force_update_paths() -> None:
    script = (ROOT / "scripts/sync-template.sh").read_text()

    assert "resolve_profile_force_updates" in script
    assert 'path_matches_any_pattern "$dest_rel" "$profile_force_updates"' in script
    assert 'FORCE="true"' in script
    assert 'FORCE="$saved_path_force"' in script


def _run_fsa_mode(*, repository: str, canonical_owner: str = "Interested-Deving-1896") -> subprocess.CompletedProcess[str]:
    env = os.environ.copy()
    env.update({
        "GITHUB_REPOSITORY": repository,
        "GITHUB_REPOSITORY_OWNER": repository.split("/", 1)[0],
        "REPO_OWNER": repository.split("/", 1)[0],
        "FSA_CANONICAL_OWNER": canonical_owner,
        "FSA_MANAGED": "",
        "GH_TOKEN": "",
    })
    return subprocess.run(
        ["bash", "-c", 'source scripts/includes/fsa-mode.sh && fsa_is_managed'],
        cwd=ROOT,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )


def test_canonical_repository_is_managed_without_api_token() -> None:
    result = _run_fsa_mode(repository="Interested-Deving-1896/fork-sync-all")
    assert result.returncode == 0
    assert "Canonical repository Interested-Deving-1896/fork-sync-all" in result.stderr


def test_fork_named_fork_sync_all_is_not_canonical_without_matching_owner() -> None:
    result = _run_fsa_mode(repository="example-owner/fork-sync-all")
    assert result.returncode != 0
    assert "No GH_TOKEN" in result.stderr


def test_canonical_owner_override_is_honored() -> None:
    result = _run_fsa_mode(
        repository="Example-Canonical/fork-sync-all",
        canonical_owner="Example-Canonical",
    )
    assert result.returncode == 0
    assert "Canonical repository Example-Canonical/fork-sync-all" in result.stderr
