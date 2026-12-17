"""Regression tests for registered-import target creation."""

import os
from pathlib import Path
import subprocess


ROOT = Path(__file__).resolve().parents[1]
GH_API = ROOT / "scripts/includes/gh-api.sh"
SYNC_SCRIPT = ROOT / "scripts/sync-registered-imports.sh"
IMPORT_SCRIPT = ROOT / "scripts/import-repo.sh"


def run_helper(owner: str) -> subprocess.CompletedProcess[str]:
    script = f"""
set -uo pipefail
export GH_TOKEN=test-token
source {GH_API!s}
gh_get() {{ printf '%s' '{{"login":"alice"}}'; }}
gh_api() {{ printf '%s\n' "$@"; }}
_GH_AUTH_LOGIN=''
gh_create_repo {owner} demo
"""
    return subprocess.run(
        ["bash", "-c", script],
        cwd=ROOT,
        env=os.environ,
        capture_output=True,
        text=True,
        check=False,
    )


def test_authenticated_user_repo_uses_user_endpoint() -> None:
    result = run_helper("alice")

    assert result.returncode == 0, result.stderr
    assert "https://api.github.com/user/repos" in result.stdout
    assert "/orgs/alice/repos" not in result.stdout


def test_organization_repo_uses_org_endpoint() -> None:
    result = run_helper("example-org")

    assert result.returncode == 0, result.stderr
    assert "https://api.github.com/orgs/example-org/repos" in result.stdout


def test_source_is_cloned_before_missing_target_is_created() -> None:
    script = SYNC_SCRIPT.read_text()
    function_body = script.split("sync_entry() {", 1)[1].split("\n}", 1)[0]

    assert function_body.index("git clone --mirror") < function_body.index(
        'ensure_gh_repo "$target_name" "$source_format"'
    )
    assert "stale registry entry" in function_body


def test_workflow_passes_dispatch_filters_to_sync_script() -> None:
    workflow = (ROOT / ".github/workflows/sync-registered-imports.yml").read_text()

    assert "REPO_FILTER: ${{ inputs.repo_filter || '' }}" in workflow
    assert "DRY_RUN: ${{ inputs.dry_run || false }}" in workflow
    assert "SOURCE_FILTER: ${{ inputs.source_filter || '' }}" in workflow
    assert "FORCE_SYNC: ${{ inputs.force_sync || false }}" in workflow


def test_registry_does_not_self_sync_deleted_taubyte_repo() -> None:
    registry = (ROOT / "registered-imports.json").read_text()

    assert '"source_url": "https://github.com/Interested-Deving-1896/taubyte"' not in registry


def test_force_sync_bypasses_recent_push_gate_instead_of_using_epoch_cutoff() -> None:
    script = SYNC_SCRIPT.read_text()

    assert '[[ "$FORCE_SYNC" == "true" ]] && SYNC_CUTOFF=0' not in script
    assert (
        'if [[ "$FORCE_SYNC" != "true" ]] && '
        'target_pushed_since "$target_name" "$SYNC_CUTOFF"; then'
    ) in script



def test_git_object_format_helper_requests_explicit_sha256_by_default() -> None:
    script = f"""
set -uo pipefail
export GH_TOKEN=test-token
source {GH_API!s}
gh_get() {{ printf '%s' '{{"login":"alice"}}'; }}
gh_api() {{ printf '%s\n' "$@"; }}
_GH_AUTH_LOGIN=''
gh_create_repo alice demo
"""
    result = subprocess.run(
        ["bash", "-c", script],
        cwd=ROOT,
        env=os.environ,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    assert '"hash_algorithm": "sha256"' in result.stdout


def test_git_object_format_rejects_unknown_creation_format() -> None:
    script = f"""
set -uo pipefail
export GH_TOKEN=test-token
source {GH_API!s}
gh_create_repo alice demo sha512
"""
    result = subprocess.run(
        ["bash", "-c", script],
        cwd=ROOT,
        env=os.environ,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 2
    assert "invalid Git object format" in result.stderr


def test_registered_import_detects_source_format_before_create_and_push() -> None:
    script = SYNC_SCRIPT.read_text()
    function_body = script.split("sync_entry() {", 1)[1].split("\n}", 1)[0]
    assert function_body.index("git clone --mirror") < function_body.index(
        'git_repo_object_format "$work_dir"'
    )
    assert function_body.index('git_repo_object_format "$work_dir"') < function_body.index(
        'ensure_gh_repo "$target_name" "$source_format"'
    )
    assert "gh_repo_hash_algorithm" in script
    assert "Object-format mismatch" in script



def test_manual_import_clones_and_detects_source_format_before_creating_target() -> None:
    script = IMPORT_SCRIPT.read_text()
    assert script.index('git clone --mirror "$clone_url"') < script.index(
        'git_repo_object_format "$work_dir/repo.git"'
    )
    assert script.index('git_repo_object_format "$work_dir/repo.git"') < script.index(
        'gh_create_repo "$GITHUB_OWNER" "$target_name" "$source_format"'
    )
    assert 'gh_repo_hash_algorithm "${GITHUB_OWNER}/${target_name}"' in script
    assert 'Object-format mismatch' in script
    assert 'gh_create_repo "$org" "$target_name" "$source_format"' in script



def test_mirror_writers_preflight_source_and_destination_object_formats() -> None:
    mirror_to_osp = (ROOT / "scripts/mirror-to-osp.sh").read_text()
    mirror_orgs = (ROOT / "scripts/mirror-orgs.sh").read_text()
    for script in (mirror_to_osp, mirror_orgs):
        assert "git_repo_object_format" in script
        assert "gh_repo_hash_algorithm" in script
        assert "object-format mismatch" in script.lower()


def test_rpm_and_flatpak_orphan_repos_match_destination_object_format() -> None:
    for name in ("mirror-rpm.sh", "mirror-flatpak.sh"):
        script = (ROOT / "scripts" / name).read_text()
        assert "gh_repo_hash_algorithm" in script
        assert 'git init --object-format="$target_format"' in script
