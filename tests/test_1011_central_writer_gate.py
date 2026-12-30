"""Offline tests for centralized #1011 writer-boundary containment."""
from pathlib import Path
import re
import subprocess

ROOT = Path(__file__).resolve().parents[1]
GATE = "fsa-api/uaa/lib/1011-writer-authorization.sh"


def read(path: str) -> str:
    return (ROOT / path).read_text(encoding="utf-8")


def run_gate(writer: str, dry_run: str) -> str:
    script = f'''
respond_json() {{ printf 'JSON:%s:%s\\n' "$1" "$2"; }}
respond_error() {{ printf 'ERROR:%s:%s\\n' "$1" "$2"; }}
source "{ROOT / GATE}"
uaa_1011_writer_gate "{writer}" "{dry_run}"
'''
    result = subprocess.run(
        ["bash", "-c", script], capture_output=True, text=True, check=False
    )
    assert result.returncode == 0, result.stderr
    return result.stdout


def test_central_gate_allows_only_plan_mode_and_denies_live():
    plan = run_gate("unit.test.writer", "true")
    assert '"action": "plan_only"' in plan
    assert '"live_execution": false' in plan
    denied = run_gate("unit.test.writer", "false")
    assert "ERROR:403:" in denied
    assert "verified immutable #1011 authorization is not integrated" in denied


def test_central_gate_rejects_non_boolean_dry_run():
    invalid = run_gate("unit.test.writer", "yes")
    assert "ERROR:400:" in invalid


def test_json_gate_defaults_to_plan_and_rejects_malformed_or_non_object():
    script = f'''
respond_json() {{ printf 'JSON:%s:%s\\n' "$1" "$2"; }}
respond_error() {{ printf 'ERROR:%s:%s\\n' "$1" "$2"; }}
source "{ROOT / GATE}"
uaa_1011_writer_gate_json "test.writer" '{{"target":"x"}}'
uaa_1011_writer_gate_json "test.writer" '{{"dry_run":false}}'
uaa_1011_writer_gate_json "test.writer" '[]'
uaa_1011_writer_gate_json "test.writer" '{{"dry_run":"false"}}'
'''
    result = subprocess.run(["bash", "-c", script], capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
    assert result.stdout.count('"action": "plan_only"') == 1
    assert "ERROR:403:" in result.stdout
    assert result.stdout.count("ERROR:400:") == 2


def test_selected_writer_paths_delegate_to_the_shared_gate_before_any_writer():
    release = read("fsa-api/uaa/adapters/github/create-release.sh")
    permissions = read("fsa-api/uaa/adapters/github/bulk-permissions.sh")
    flush = read("fsa-api/core/adapters/chain/flush.sh")
    for source, writer in (
        (release, "uaa.github.releases.create"),
        (permissions, "uaa.github.org.permissions"),
    ):
        assert "uaa_1011_writer_gate_json" in source
        assert writer in source
        assert "urllib.request" not in source
        assert "GH_TOKEN" not in source
    assert 'uaa_1011_writer_gate "fsa.chain.flush.dispatch"' in flush
    assert flush.index("uaa_1011_writer_gate") < flush.index("fsa_quota_check") if "fsa_quota_check" in flush else True
    assert "fsa_api_post" not in flush
    # Match executable source directives, not the explanatory comment naming
    # the adapter that this path intentionally avoids.
    assert re.search(r'^\\s*(?:source|\\.)\\s+.*(?:^|/)fsa-adapter\\.sh(?:\\s|$)', flush, re.MULTILINE) is None
    assert re.search(r'^\\s*(?:source|\\.)\\s+.*(?:^|/)platform-adapter\\.sh(?:\\s|$)', flush, re.MULTILINE) is None


def test_shell_syntax_for_central_gate_and_selected_writers():
    for path in (
        GATE,
        "fsa-api/uaa/adapters/github/create-release.sh",
        "fsa-api/uaa/adapters/github/bulk-permissions.sh",
        "fsa-api/core/adapters/chain/flush.sh",
    ):
        result = subprocess.run(
            ["bash", "-n", str(ROOT / path)],
            capture_output=True,
            text=True,
            check=False,
        )
        assert result.returncode == 0, f"{path}: {result.stderr}"


def test_adapter_loader_sources_the_central_gate():
    source = read("fsa-api/uaa/lib/adapter.sh")
    assert '1011-writer-authorization.sh' in source
