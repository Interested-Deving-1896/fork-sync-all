"""Regression guards for the monorepo import writer's fail-closed behaviour."""
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "merge-to-monorepo.sh"


def read_script():
    return SCRIPT.read_text(encoding="utf-8")


def test_script_has_valid_bash_syntax():
    result = subprocess.run(["bash", "-n", str(SCRIPT)], capture_output=True, text=True)
    assert result.returncode == 0, result.stderr


def test_user_owned_repository_uses_authenticated_user_endpoint():
    text = read_script()
    assert 'create_endpoint="${GH_API}/user/repos"' in text
    assert 'create_endpoint="${GH_API}/orgs/${MONOREPO_OWNER}/repos"' in text
    assert 'gh_api GET "${GH_API}/user"' in text
    assert "Target owner" in text


def test_lfs_transfer_and_integrity_are_mandatory_when_requested():
    text = read_script()
    assert 'git -C "$work_dir" lfs fetch --all' in text
    assert 'git -C "$work_dir" lfs fsck' in text
    assert 'git -C "$work_dir" lfs fetch --all 2>/dev/null || true' not in text


def test_merge_conflicts_do_not_use_ours_strategy():
    text = read_script()
    assert "-s ours" not in text
    assert "refusing an implicit ours-strategy merge" in text


def test_partial_import_is_rejected_before_push():
    text = read_script()
    assert 'if (( failed > 0 || merged != total )); then' in text
    assert "destination was not pushed" in text


def test_destination_push_is_fast_forward_only():
    text = read_script()
    push_section = text.split("# Ordinary fast-forward push only.", 1)[1].split("echo \"\"", 1)[0]
    assert "--force" not in push_section
    assert "--force-with-lease" not in push_section
    assert "Fast-forward push rejected" in text


def test_source_fetch_errors_are_not_ignored():
    text = read_script()
    assert 'git -C "$mono_dir" fetch "$remote_name" --tags 2>/dev/null || true' not in text
    assert "Could not fetch source history" in text
    assert "Fetch failed for ${url}" in text
