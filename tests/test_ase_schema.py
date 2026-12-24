from __future__ import annotations

import json
from pathlib import Path
import subprocess
import sys


ROOT = Path(__file__).resolve().parents[1]
VALIDATOR = ROOT / "scripts" / "validate-ase-snapshot.py"
FIXTURE = ROOT / "tests" / "fixtures" / "ase" / "source-authoritative.json"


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
