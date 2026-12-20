"""Safety regression tests for the KDE mirror writer scripts."""
from pathlib import Path

ROOT = Path(__file__).parents[1]


def read_script(name):
    return (ROOT / "scripts" / name).read_text(encoding="utf-8")


def test_neon_project_enumeration_is_paginated():
    script = read_script("sync-kde-neon-mirrors.sh")
    assert 'response.headers.get("X-Next-Page"' in script
    assert "elif len(batch) == 100" in script
    assert "page += 1" in script


def test_both_mirror_scripts_skip_push_in_dry_run_mode():
    for name in ("sync-kde-neon-mirrors.sh", "sync-kde-groups-mirrors.sh"):
        script = read_script(name)
        dry_run = script.index('if [[ "${DRY_RUN,,}" == "true" ]]')
        push = script.index('git -C "${work_dir}" push')
        assert dry_run < push
        assert "no push performed" in script[dry_run:push]
        assert "SKIPPED=$((SKIPPED + 1))" in script[dry_run:push]


def test_gitlab_token_is_not_interpolated_into_python_source():
    for name in ("sync-kde-neon-mirrors.sh", "sync-kde-groups-mirrors.sh"):
        script = read_script(name)
        assert 'os.environ["GITLAB_TOKEN"]' in script
        assert 'TOKEN = "${GITLAB_TOKEN}"' not in script
