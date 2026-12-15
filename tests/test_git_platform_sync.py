from pathlib import Path
import os
import subprocess


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts/git-platform-sync.sh"
WORKFLOW = ROOT / ".github/workflows/git-platform-sync.yml"


def _fake_workspace(tmp_path: Path):
    script_dir = tmp_path / "scripts"
    includes = script_dir / "includes"
    includes.mkdir(parents=True)
    script = script_dir / "git-platform-sync.sh"
    script.write_text(SCRIPT.read_text())
    (includes / "budget.sh").write_text(
        "budget_init() { :; }\nbudget_check() { return 0; }\n"
    )
    adapter_log = tmp_path / "adapter.log"
    (includes / "platform-adapter.sh").write_text(
        """
pa_init() { echo "init" >> "$FAKE_ADAPTER_LOG"; }
pa_clone_url() { echo "https://invalid.example/source/repo.git"; }
pa_push_url() { echo "https://invalid.example/dest/repo.git"; }
pa_list_repos() { echo "sample"; }
pa_repo_exists() { echo "exists" >> "$FAKE_ADAPTER_LOG"; return 0; }
pa_create_repo() { echo "create" >> "$FAKE_ADAPTER_LOG"; return 0; }
"""
    )
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    fake_git = bin_dir / "git"
    fake_git.write_text(
        """#!/usr/bin/env bash
case "$1" in
  clone) mkdir -p "$5/repo.git" ;;
  branch) echo "origin/main" ;;
  tag) : ;;
  remote) : ;;
  push) echo "push" >> "$FAKE_ADAPTER_LOG" ;;
  *) exit 0 ;;
esac
"""
    )
    fake_git.chmod(0o755)
    env = os.environ.copy()
    env.update(
        {
            "PATH": f"{bin_dir}:{env.get('PATH', '')}",
            "FAKE_ADAPTER_LOG": str(adapter_log),
            "SOURCE_PLATFORM": "github",
            "SOURCE_ORG": "source-org",
            "SOURCE_TOKEN": "fake-source-token",
            "DEST_PLATFORM": "gitlab",
            "DEST_ORG": "dest-org",
            "DEST_TOKEN": "fake-dest-token",
            "DIRECTION": "push",
            "BUDGET_MINUTES": "1",
        }
    )
    return script, env, adapter_log


def test_pull_leg_swaps_platform_credentials_and_hosts() -> None:
    script = SCRIPT.read_text()
    assert (
        '_run_leg "$DEST_PLATFORM" "$DEST_ORG" "$DEST_TOKEN" "${DEST_HOST:-}" \\\n'
        '      "$SOURCE_PLATFORM" "$SOURCE_ORG" "$SOURCE_TOKEN" "${SOURCE_HOST:-}" "false"'
    ) in script


def test_sync_helpers_use_direction_specific_credentials() -> None:
    script = SCRIPT.read_text()
    assert 'PLATFORM_TOKEN="$from_token"' in script
    assert 'PLATFORM_HOST="$from_host" pa_init "$from_platform" "$from_host"' in script
    assert 'PLATFORM_TOKEN="$to_token"' in script
    assert 'PLATFORM_HOST="$to_host" pa_init "$to_platform" "$to_host"' in script


def test_return_trap_captures_tmpdir_before_local_scope_ends() -> None:
    script = SCRIPT.read_text()
    assert 'trap "rm -rf -- \'$tmpdir\'" RETURN' in script


def test_dry_run_skips_all_adapter_and_git_operations(tmp_path: Path) -> None:
    script, env, adapter_log = _fake_workspace(tmp_path)
    env["DRY_RUN"] = "true"
    for key in ("SOURCE_PLATFORM", "SOURCE_ORG", "SOURCE_TOKEN", "DEST_PLATFORM", "DEST_ORG", "DEST_TOKEN"):
        env.pop(key, None)
    result = subprocess.run(
        ["bash", str(script)], env=env, text=True, capture_output=True, check=False
    )
    assert result.returncode == 0, result.stderr
    assert "provider and git operations are skipped" in result.stderr
    assert not adapter_log.exists()


def test_live_mode_uses_only_fake_adapter_and_fake_git(tmp_path: Path) -> None:
    script, env, adapter_log = _fake_workspace(tmp_path)
    env["DRY_RUN"] = "false"
    result = subprocess.run(
        ["bash", str(script)], env=env, text=True, capture_output=True, check=False
    )
    assert result.returncode == 0, result.stderr
    calls = adapter_log.read_text()
    assert "create" in calls
    assert "push" in calls


def test_missing_or_malformed_dry_run_fails_before_adapter_initialization(
    tmp_path: Path,
) -> None:
    script, env, adapter_log = _fake_workspace(tmp_path)
    for value in (None, "", "TRUE", "yes", "1", " false "):
        candidate = env.copy()
        if value is None:
            candidate.pop("DRY_RUN", None)
        else:
            candidate["DRY_RUN"] = value
        result = subprocess.run(
            ["bash", str(script)], env=candidate, text=True, capture_output=True,
            check=False,
        )
        assert result.returncode != 0, value
    assert not adapter_log.exists()


def test_workflow_pins_schedule_workflow_run_and_manual_paths_to_dry_run() -> None:
    workflow = WORKFLOW.read_text()
    assert "  schedule:" in workflow
    assert "  workflow_run:" in workflow
    assert "  workflow_dispatch:" in workflow
    assert "DRY_RUN: 'true'" in workflow
    assert "inputs.dry_run" not in workflow
    sync_step = workflow.split("      - name: Sync repos", 1)[1].split("      - name: Write summary", 1)[0]
    assert "secrets." not in sync_step
    assert "SOURCE_TOKEN" not in sync_step
    assert "DEST_TOKEN" not in sync_step
