import hashlib
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CLI = ROOT / "scripts" / "operation_lifecycle_cli.py"


def request():
    revision = "a" * 40
    return {
        "mode": "preflight",
        "operation": {
            "schema_version": "1.0", "operation_id": "cli-op",
            "operation_type": "audit", "target": "owner/repo", "revision": revision,
            "acceptance_criteria": ["checks-pass"],
            "policy": {"required_evidence": ["source_revision"]},
        },
        "evidence": [{
            "evidence_id": "ev-source", "kind": "source_revision",
            "status": "observed", "source": "git", "revision": revision,
            "locator": "commit:" + revision,
        }],
    }


def run_cli(payload):
    return subprocess.run(
        [sys.executable, str(CLI)], input=json.dumps(payload), text=True,
        capture_output=True, check=False,
    )


def test_cli_preflight_reads_stdin_and_emits_json():
    result = run_cli(request())
    assert result.returncode == 0
    evaluated = json.loads(result.stdout)
    assert evaluated["status"] == "ready_with_warnings"
    assert evaluated["evidence"][0]["status"] == "declared"
    assert result.stderr == ""


def test_cli_accepts_offline_provider_snapshots_conservatively():
    payload = request()
    payload["evidence"] = []
    snapshot = {
        "schema_version": "1.0",
        "adapter_id": "github",
        "source_revision": "a" * 40,
        "captured_at": "2026-11-21T12:00:00Z",
        "evidence": [{
            "evidence_id": "ev-github",
            "kind": "source_revision",
            "status": "observed",
            "revision": "a" * 40,
            "locator": "commit:" + "a" * 40,
        }],
    }
    encoded = json.dumps(snapshot, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    snapshot["snapshot_digest"] = hashlib.sha256(encoded.encode("utf-8")).hexdigest()
    payload["evidence_snapshots"] = {"github": snapshot}
    result = run_cli(payload)
    assert result.returncode == 0
    evaluated = json.loads(result.stdout)
    assert evaluated["status"] == "ready_with_warnings"
    assert evaluated["evidence"][0]["source"] == "github"
    assert evaluated["evidence"][0]["status"] == "declared"


def test_cli_rejects_tampered_provider_snapshot():
    payload = request()
    payload["evidence"] = []
    payload["evidence_snapshots"] = {"github": {
        "schema_version": "1.0", "adapter_id": "github",
        "source_revision": "a" * 40, "captured_at": "2026-11-21T12:00:00Z",
        "evidence": [{
            "evidence_id": "ev-github", "kind": "source_revision",
            "status": "observed", "revision": "a" * 40, "locator": "commit:a",
        }],
        "snapshot_digest": "0" * 64,
    }}
    result = run_cli(payload)
    assert result.returncode == 2
    assert "snapshot_digest mismatch" in json.loads(result.stderr)["error"]


def test_cli_rejects_unknown_mode_without_traceback():
    payload = request()
    payload["mode"] = "execute"
    result = run_cli(payload)
    assert result.returncode == 2
    assert json.loads(result.stderr)["status"] == "invalid_request"
    assert result.stdout == ""


def test_cli_rejects_invalid_json():
    result = subprocess.run(
        [sys.executable, str(CLI)], input="{", text=True,
        capture_output=True, check=False,
    )
    assert result.returncode == 2
    assert json.loads(result.stderr)["status"] == "invalid_request"


def test_cli_does_not_create_or_modify_request_file(tmp_path):
    source = tmp_path / "request.json"
    payload = request()
    source.write_text(json.dumps(payload), encoding="utf-8")
    before = source.read_bytes()
    result = subprocess.run(
        [sys.executable, str(CLI), "--input", str(source)],
        text=True, capture_output=True, check=False,
    )
    assert result.returncode == 0
    assert source.read_bytes() == before
    assert json.loads(result.stdout)["authority"]["mutation_performed"] is False



def test_cli_downgrades_caller_asserted_observed_and_approved_evidence():
    payload = request()
    payload["evidence"][0]["status"] = "human_approved"
    result = run_cli(payload)
    assert result.returncode == 0
    evaluated = json.loads(result.stdout)
    assert evaluated["evidence"][0]["status"] == "declared"
    assert evaluated["status"] == "ready_with_warnings"
    assert "independent verification required" in evaluated["evidence"][0]["summary"]
