"""Fail-closed safety checks for the codebase sync API adapter."""

from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SYNC_SCRIPT = ROOT / "fsa-api" / "core" / "adapters" / "codebase" / "sync.sh"


def test_codebase_sync_defaults_to_dry_run() -> None:
    source = SYNC_SCRIPT.read_text()
    assert 'DRY_RUN="${BODY_dry_run:-true}"' in source


def test_codebase_sync_denies_live_requests_without_global_gate() -> None:
    source = SYNC_SCRIPT.read_text()
    guard = "if not dry_run:"
    gate_error = "'reason'] = 'global_authorization_gate_unavailable'"
    assert guard in source
    assert gate_error in source
    assert source.index(guard) < source.index("elif node_position == 'source':")


def test_force_cannot_bypass_dry_run_branch() -> None:
    source = SYNC_SCRIPT.read_text()
    assert "if dry_run:" in source
    assert "if dry_run and not force:" not in source
    assert "if force:" in source  # force only selects the proposed workflow/input
    assert source.index("if dry_run:") < source.index("else:\n        url = f'https://api.github.com/")

def test_embedded_python_guard_is_syntactically_valid() -> None:
    source = SYNC_SCRIPT.read_text()
    marker = "python3 - << PYEOF\\n"
    start = source.index(marker) + len(marker)
    end = source.index("\\nPYEOF", start)
    compile(source[start:end], str(SYNC_SCRIPT), "exec")

