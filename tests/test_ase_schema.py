from __future__ import annotations

import json
from pathlib import Path
import subprocess
import sys


ROOT = Path(__file__).resolve().parents[1]
VALIDATOR = ROOT / "scripts" / "validate-ase-snapshot.py"
FIXTURE = ROOT / "tests" / "fixtures" / "ase" / "source-authoritative.json"
ADAPTER_SCHEMA = ROOT / "schemas" / "agnostic-sync-adapter.schema.json"
ADAPTER_FIXTURE = ROOT / "tests" / "fixtures" / "ase" / "read-only-adapter.json"


def run_validator(path: Path):
    return subprocess.run(
        [sys.executable, str(VALIDATOR), str(path)],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )


def test_published_schema_and_fixture_validate():
    result = run_validator(FIXTURE)

    assert result.returncode == 0, result.stdout + result.stderr
    assert "conforms" in result.stdout


def test_validator_rejects_missing_required_fields(tmp_path: Path):
    snapshot = json.loads(FIXTURE.read_text(encoding="utf-8"))
    snapshot.pop("authority")
    path = tmp_path / "missing-authority.json"
    path.write_text(json.dumps(snapshot), encoding="utf-8")

    result = run_validator(path)

    assert result.returncode == 1
    assert "authority" in result.stderr


def test_validator_rejects_invalid_timestamp_format(tmp_path: Path):
    snapshot = json.loads(FIXTURE.read_text(encoding="utf-8"))
    snapshot["observed_at"] = "not-a-timestamp"
    path = tmp_path / "invalid-time.json"
    path.write_text(json.dumps(snapshot), encoding="utf-8")

    result = run_validator(path)

    assert result.returncode == 1
    assert "date-time" in result.stderr


def test_validator_rejects_unknown_root_properties(tmp_path: Path):
    snapshot = json.loads(FIXTURE.read_text(encoding="utf-8"))
    snapshot["unexpected"] = True
    path = tmp_path / "unknown-property.json"
    path.write_text(json.dumps(snapshot), encoding="utf-8")

    result = run_validator(path)

    assert result.returncode == 1
    assert "unexpected" in result.stderr



def run_adapter_validator(path: Path):
    return subprocess.run(
        [
            sys.executable, str(VALIDATOR), str(path),
            "--schema", str(ADAPTER_SCHEMA),
        ],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )


def test_read_only_adapter_capability_contract_validates():
    result = run_adapter_validator(ADAPTER_FIXTURE)

    assert result.returncode == 0, result.stdout + result.stderr
    assert "conforms" in result.stdout


def test_adapter_contract_rejects_write_capability_without_guards(tmp_path: Path):
    adapter = json.loads(ADAPTER_FIXTURE.read_text(encoding="utf-8"))
    adapter["capabilities"]["write_operations"] = ["update"]
    path = tmp_path / "unsafe-adapter.json"
    path.write_text(json.dumps(adapter), encoding="utf-8")

    result = run_adapter_validator(path)

    assert result.returncode == 1
    assert "conditional_write" in result.stderr or "read_after_write_verification" in result.stderr


def test_adapter_contract_rejects_execution_enablement(tmp_path: Path):
    adapter = json.loads(ADAPTER_FIXTURE.read_text(encoding="utf-8"))
    adapter["execution_enabled"] = True
    path = tmp_path / "executable-adapter.json"
    path.write_text(json.dumps(adapter), encoding="utf-8")

    result = run_adapter_validator(path)

    assert result.returncode == 1
    assert "execution_enabled" in result.stderr



def test_adapter_contract_rejects_inconsistent_pagination_claim(tmp_path: Path):
    adapter = json.loads(ADAPTER_FIXTURE.read_text(encoding="utf-8"))
    adapter["capabilities"]["pagination"]["completeness_signal"] = "none"
    path = tmp_path / "inconsistent-pagination.json"
    path.write_text(json.dumps(adapter), encoding="utf-8")

    result = run_adapter_validator(path)

    assert result.returncode == 1
    assert "completeness_signal" in result.stderr
