from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[1]
SCRIPT = REPO_ROOT / "scripts" / "sync-upstream-mirrors.sh"


def _fake_tools(tmp_path: Path) -> tuple[Path, Path]:
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    curl = bin_dir / "curl"
    curl.write_text(
        "#!/bin/sh\n"
        "cat <<'JSON'\n"
        + json.dumps(
            [
                {
                    "id": 1,
                    "name": "mirror-one",
                    "http_url_to_repo": "https://gitlab.com/openos-project/upstream-mirrors/mirror-one.git",
                    "import_url": "https://github.com/example/mirror-one.git",
                }
            ]
        )
        + "\nJSON\n",
        encoding="utf-8",
    )
    git = bin_dir / "git"
    git.write_text(
        "#!/bin/sh\n"
        'printf "%s\\n" "$*" >> "$GIT_CALL_LOG"\n'
        'if [ "$1" = "clone" ]; then mkdir -p "$3"; fi\n'
        "exit 0\n",
        encoding="utf-8",
    )
    curl.chmod(0o755)
    git.chmod(0o755)
    return bin_dir, tmp_path / "git-calls.log"


def _run(tmp_path: Path, **extra_env: str) -> tuple[subprocess.CompletedProcess[str], Path]:
    bin_dir, log = _fake_tools(tmp_path)
    env = os.environ.copy()
    env.update(
        {
            "PATH": f"{bin_dir}{os.pathsep}{env['PATH']}",
            "GITLAB_TOKEN": "test-token",
            "GIT_CALL_LOG": str(log),
            "APPLY_CHANGES": "false",
            "DRY_RUN": "false",
        }
    )
    env.update(extra_env)
    result = subprocess.run(
        ["bash", str(SCRIPT)],
        cwd=REPO_ROOT,
        env=env,
        text=True,
        capture_output=True,
        check=False,
        timeout=20,
    )
    return result, log


def test_apply_false_forces_dry_run_even_when_dry_run_false(tmp_path: Path) -> None:
    result, log = _run(tmp_path, APPLY_CHANGES="false", DRY_RUN="false")

    assert result.returncode == 0, result.stderr
    assert "DRY RUN" in result.stderr
    assert not log.exists()


def test_repository_filter_prevents_unmatched_mirror_operations(tmp_path: Path) -> None:
    result, log = _run(
        tmp_path,
        APPLY_CHANGES="true",
        DRY_RUN="false",
        REPO_FILTER="does-not-match",
    )

    assert result.returncode == 0, result.stderr
    assert "does not match repo filter" in result.stderr
    assert not log.exists()


def test_explicit_apply_and_matching_filter_reach_git_operations(tmp_path: Path) -> None:
    result, log = _run(
        tmp_path,
        APPLY_CHANGES="true",
        DRY_RUN="false",
        REPO_FILTER="mirror-one",
    )

    assert result.returncode == 0, result.stderr
    calls = log.read_text(encoding="utf-8").splitlines()
    assert calls[0].startswith("clone --mirror ")
    assert calls[1].startswith("push --mirror ")
