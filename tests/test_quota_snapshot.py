import os
import subprocess
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "includes" / "quota-snapshot.sh"


def run_quota_snapshot(tmp_path, body, http_status="200", curl_exit="0"):
    fake_bin = tmp_path / "bin"
    fake_bin.mkdir()
    curl = fake_bin / "curl"
    curl.write_text(
        "#!/bin/sh\n"
        "out=''\n"
        "while [ \"$#\" -gt 0 ]; do\n"
        "  if [ \"$1\" = '-o' ]; then out=\"$2\"; shift 2; else shift; fi\n"
        "done\n"
        "printf '%s' \"$MOCK_RATE_LIMIT_BODY\" > \"$out\"\n"
        "printf '%s' \"$MOCK_HTTP_STATUS\"\n"
        "exit \"$MOCK_CURL_EXIT\"\n"
    )
    curl.chmod(0o755)

    output = tmp_path / "github-output"
    env = os.environ.copy()
    env.update(
        {
            "PATH": f"{fake_bin}:{env['PATH']}",
            "GH_TOKEN": "test-token",
            "MIN_QUOTA": "300",
            "GITHUB_OUTPUT": str(output),
            "MOCK_RATE_LIMIT_BODY": body,
            "MOCK_HTTP_STATUS": http_status,
            "MOCK_CURL_EXIT": curl_exit,
            "QUOTA_SILENT": "true",
        }
    )
    subprocess.run(
        ["bash", "-c", 'source "$1"; quota_snapshot', "_", str(SCRIPT)],
        cwd=ROOT,
        env=env,
        text=True,
        capture_output=True,
        check=True,
    )
    return output.read_text()


def test_quota_snapshot_fails_closed_and_reports_http_failure(tmp_path):
    output = run_quota_snapshot(
        tmp_path,
        '{"message":"rate limit endpoint unavailable"}',
        http_status="403",
    )

    assert "remaining=0" in output
    assert "reset_ts=0" in output
    assert "reset_time=unknown" in output
    assert "quota_status=unavailable" in output
    assert "skip=true" in output


def test_quota_snapshot_formats_valid_rate_limit_response(tmp_path):
    output = run_quota_snapshot(
        tmp_path,
        '{"resources":{"core":{"remaining":500,"reset":1893456000}}}',
    )

    assert "remaining=500" in output
    assert "reset_ts=1893456000" in output
    assert "quota_status=ok" in output
    assert "skip=false" in output
    assert "reset_time=unknown" not in output



def test_quota_snapshot_fails_closed_on_transport_failure(tmp_path):
    output = run_quota_snapshot(
        tmp_path,
        "",
        http_status="000",
        curl_exit="7",
    )

    assert "remaining=0" in output
    assert "reset_ts=0" in output
    assert "reset_time=unknown" in output
    assert "quota_status=unavailable" in output
    assert "skip=true" in output


def test_quota_snapshot_fails_closed_on_malformed_success_response(tmp_path):
    output = run_quota_snapshot(
        tmp_path,
        "{not-json",
        http_status="200",
    )

    assert "remaining=0" in output
    assert "reset_ts=0" in output
    assert "reset_time=unknown" in output
    assert "quota_status=unavailable" in output
    assert "skip=true" in output


def test_quota_snapshot_fails_closed_on_invalid_numeric_fields(tmp_path):
    output = run_quota_snapshot(
        tmp_path,
        '{"resources":{"core":{"remaining":500,"reset":true}}}',
    )

    assert "remaining=0" in output
    assert "reset_ts=0" in output
    assert "reset_time=unknown" in output
    assert "quota_status=unavailable" in output
    assert "skip=true" in output
