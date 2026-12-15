from pathlib import Path
import os
import subprocess

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "sync-upstream-mirrors.sh"


def run_with_fake_curl(tmp_path, *, status="200", body="[]"):
    fake_bin = tmp_path / "bin"
    fake_bin.mkdir()
    curl = fake_bin / "curl"
    curl.write_text(
        """#!/usr/bin/env bash
set -euo pipefail
output=""
while (($#)); do
  case "$1" in
    --output) output="$2"; shift 2 ;;
    --write-out) shift 2 ;;
    *) shift ;;
  esac
done
printf '%s' "$FAKE_BODY" > "$output"
printf '%s' "$FAKE_STATUS"
"""
    )
    curl.chmod(0o755)
    env = os.environ.copy()
    env.update(
        {
            "PATH": f"{fake_bin}:{env['PATH']}",
            "GITLAB_TOKEN": "test-token",
            "FAKE_STATUS": status,
            "FAKE_BODY": body,
        }
    )
    return subprocess.run(
        ["bash", str(SCRIPT)],
        cwd=ROOT,
        env=env,
        text=True,
        capture_output=True,
        check=False,
    )


def test_gitlab_http_errors_include_status_and_response_body(tmp_path):
    result = run_with_fake_curl(
        tmp_path, status="403", body='{"message":"insufficient_scope"}'
    )
    assert result.returncode != 0
    assert "HTTP 403" in result.stderr
    assert "insufficient_scope" in result.stderr


def test_gitlab_transport_failure_is_reported(tmp_path):
    fake_bin = tmp_path / "bin"
    fake_bin.mkdir()
    curl = fake_bin / "curl"
    curl.write_text(
        """#!/usr/bin/env bash
set -euo pipefail
output=""
while (($#)); do
  case "$1" in
    --output) output="$2"; shift 2 ;;
    --write-out) shift 2 ;;
    *) shift ;;
  esac
done
printf '%s' '{"message":"connection reset"}' > "$output"
exit 7
"""
    )
    curl.chmod(0o755)
    env = os.environ.copy()
    env.update({"PATH": f"{fake_bin}:{env['PATH']}", "GITLAB_TOKEN": "test-token"})
    result = subprocess.run(
        ["bash", str(SCRIPT)],
        cwd=ROOT,
        env=env,
        text=True,
        capture_output=True,
        check=False,
    )
    assert result.returncode != 0
    assert "curl exit 7" in result.stderr
    assert "connection reset" in result.stderr


def test_empty_project_list_is_a_valid_success(tmp_path):
    result = run_with_fake_curl(tmp_path, status="200", body="[]")
    assert result.returncode == 0
    assert "Found 0 mirror projects" in result.stderr


def test_non_array_response_is_rejected(tmp_path):
    result = run_with_fake_curl(
        tmp_path, status="200", body='{"message":"unexpected response"}'
    )
    assert result.returncode != 0
    assert "not a valid JSON array" in result.stderr
