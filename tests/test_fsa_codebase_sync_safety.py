"""Fail-closed tests for the FSA codebase-sync API's mutation controls."""

import json
import os
from pathlib import Path
import shutil
import subprocess


ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "fsa-api/core/adapters/codebase/sync.sh"


def run_adapter(
    tmp_path: Path,
    *,
    dry_run: str | None = "false",
    force: str = "false",
):
    adapter_root = tmp_path / "fsa-api/core"
    script = adapter_root / "adapters/codebase/sync.sh"
    script.parent.mkdir(parents=True)
    shutil.copyfile(SOURCE, script)

    lib = adapter_root / "lib"
    lib.mkdir(parents=True)
    quota_marker = tmp_path / "quota-called"
    (lib / "fsa-adapter.sh").write_text(
        'fsa_quota_check() { : > "$QUOTA_MARKER"; return 0; }\\n'
    )

    fake_bin = tmp_path / "bin"
    fake_bin.mkdir()
    python_marker = tmp_path / "python-called"
    python_capture = tmp_path / "python-script.txt"
    fake_python = fake_bin / "python3"
    fake_python.write_text(
        '#!/usr/bin/env bash\\n'
        ': > "$PYTHON_MARKER"\\n'
        'cat > "$PYTHON_SCRIPT_CAPTURE"\\n'
        'printf "{}\\n"\\n'
    )
    fake_python.chmod(0o755)

    env = os.environ.copy()
    env.update(
        {
            "PATH": f"{fake_bin}:{env['PATH']}",
            "BODY_force": force,
            "QUOTA_MARKER": str(quota_marker),
            "PYTHON_MARKER": str(python_marker),
            "PYTHON_SCRIPT_CAPTURE": str(python_capture),
            "_FSA_ROOT": str(tmp_path),
            "GH_TOKEN": "not-a-real-token",
            "FSA_REPO": "owner/repo",
        }
    )
    if dry_run is not None:
        env["BODY_dry_run"] = dry_run

    result = subprocess.run(
        ["bash", str(script)],
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    return result, quota_marker, python_marker, python_capture


def test_dry_run_dominates_force_and_stops_before_any_work(tmp_path: Path):
    result, quota_marker, python_marker, _ = run_adapter(
        tmp_path, dry_run="true", force="true"
    )

    assert result.returncode == 0, result.stderr
    payload = json.loads(result.stdout)
    assert payload["action"] == "dry_run"
    assert payload["dispatch_suppressed"] is True
    assert payload["dry_run"] is True
    assert not quota_marker.exists()
    assert not python_marker.exists()


def test_omitted_dry_run_defaults_to_read_only(tmp_path: Path):
    result, quota_marker, python_marker, python_capture = run_adapter(
        tmp_path, dry_run=None, force="false"
    )

    assert result.returncode == 0, result.stderr
    assert quota_marker.exists()
    assert python_marker.exists()
    captured = python_capture.read_text()
    assert "dry_run       = 'true' == 'true'" in captured
    assert "if dry_run:" in captured


def test_explicit_live_request_is_blocked_before_quota_or_provider(tmp_path: Path):
    result, quota_marker, python_marker, _ = run_adapter(
        tmp_path, dry_run="false", force="false"
    )

    assert result.returncode != 0
    payload = json.loads(result.stdout)
    assert payload["ok"] is False
    assert payload["action"] == "blocked"
    assert payload["reason"] == "global_authorization_gate_unavailable"
    assert not quota_marker.exists()
    assert not python_marker.exists()


def test_invalid_dry_run_fails_closed_before_quota_or_provider(tmp_path: Path):
    result, quota_marker, python_marker, _ = run_adapter(
        tmp_path, dry_run="yes", force="false"
    )

    assert result.returncode != 0
    payload = json.loads(result.stdout)
    assert payload["ok"] is False
    assert "dry_run must be true or false" in payload["error"]
    assert not quota_marker.exists()
    assert not python_marker.exists()


def test_invalid_force_fails_closed_before_quota_or_provider(tmp_path: Path):
    result, quota_marker, python_marker, _ = run_adapter(
        tmp_path, dry_run="false", force="1"
    )

    assert result.returncode != 0
    payload = json.loads(result.stdout)
    assert payload["ok"] is False
    assert "force must be true or false" in payload["error"]
    assert not quota_marker.exists()
    assert not python_marker.exists()
