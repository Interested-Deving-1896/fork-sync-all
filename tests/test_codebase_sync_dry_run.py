from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "fsa-api" / "core" / "adapters" / "codebase" / "sync.sh"


def run_sync(dry_run: str, force: str) -> dict:
    env = os.environ.copy()
    env.update({"BODY_dry_run": dry_run, "BODY_force": force})
    # A dry-run must exit before sourcing the adapter or requiring any
    # provider credentials, repository configuration, or quota functions.
    completed = subprocess.run(
        ["bash", str(SCRIPT)],
        cwd=ROOT,
        env=env,
        check=True,
        capture_output=True,
        text=True,
    )
    return json.loads(completed.stdout)


def test_dry_run_true_force_true_never_dispatches():
    result = run_sync("true", "true")
    assert result["dry_run"] is True
    assert result["force"] is True
    assert result["action"] == "dry_run"
    assert result["node_position"] == "not_evaluated"
    assert result["would_dispatch"] is None
    assert "no adapter" in result["message"]
    assert "dispatch" in result["message"]


def test_dry_run_true_force_false_never_dispatches():
    result = run_sync("true", "false")
    assert result["dry_run"] is True
    assert result["force"] is False
    assert result["action"] == "dry_run"
    assert result["would_dispatch"] is None


def test_dry_run_guard_precedes_adapter_loading_and_quota_checks():
    source = SCRIPT.read_text(encoding="utf-8")
    guard = source.index('if [[ "${DRY_RUN}" == "true" ]]')
    adapter = source.index('source "$(dirname "${BASH_SOURCE[0]}")/../../lib/fsa-adapter.sh"')
    quota = source.index("fsa_quota_check 30")
    assert guard < adapter < quota
