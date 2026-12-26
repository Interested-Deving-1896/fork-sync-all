"""Tests for the offline platform account continuity resilience contract."""

from __future__ import annotations

import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from platform_account_continuity_resilience import validate_policy  # noqa: E402


def service(service_id: str) -> dict:
    return {
        "id": service_id,
        "kind": "repository",
        "provider": "github",
        "criticality": "critical",
        "dependencies": ["provider-account"]
    }


def recovery(service_id: str) -> dict:
    return {
        "service_id": service_id,
        "independent_copy": True,
        "alternate_access": True,
        "backup_cadence_hours": 24,
        "rpo_hours": 24,
        "rto_hours": 72,
        "last_verification": "2026-12-01T00:00:00Z"
    }


def manifest() -> dict:
    return {
        "schema_version": 1,
        "mode": "declaration",
        "services": [service("source-repository")],
        "recovery": [recovery("source-repository")]
    }


def test_example_policy_is_valid_but_not_live_verified() -> None:
    path = ROOT / "config" / "platform-account-continuity-resilience.example.json"
    result = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "platform_account_continuity_resilience.py"), "--json", str(path)],
        cwd=ROOT, capture_output=True, text=True, check=False
    )
    assert result.returncode == 0, result.stderr
    payload = json.loads(result.stdout)
    assert payload["valid"] is True
    assert payload["status"] == "policy_valid_not_live_verified"
    assert payload["live_backups_verified"] is False
    assert payload["alternate_access_verified"] is False
    assert payload["provider_calls_performed"] is False
    assert payload["writes_performed"] is False


def test_rejects_duplicate_service_and_recovery_entries() -> None:
    data = manifest()
    data["services"].append(service("source-repository"))
    data["recovery"].append(recovery("source-repository"))
    errors = validate_policy(data)
    assert any("duplicate service id" in error for error in errors)
    assert any("duplicate recovery entry" in error for error in errors)


def test_requires_recovery_declaration_for_every_service() -> None:
    data = manifest()
    data["services"].append(service("ci-service"))
    assert any("missing recovery declarations" in error for error in validate_policy(data))


def test_rejects_unknown_fields_and_invalid_enum_values() -> None:
    data = manifest()
    data["services"][0]["credential"] = "must-not-be-stored"
    data["services"][0]["kind"] = "unknown"
    errors = validate_policy(data)
    assert any("unknown field: credential" in error for error in errors)
    assert any(".kind is unsupported" in error for error in errors)


def test_rejects_invalid_recovery_types_and_timestamps() -> None:
    data = manifest()
    data["recovery"][0]["independent_copy"] = "yes"
    data["recovery"][0]["rpo_hours"] = True
    data["recovery"][0]["last_verification"] = "not-a-date"
    errors = validate_policy(data)
    assert any("independent_copy must be boolean" in error for error in errors)
    assert any("rpo_hours must be an integer" in error for error in errors)
    assert any("last_verification" in error for error in errors)


def test_rejects_unknown_service_reference() -> None:
    data = manifest()
    data["recovery"][0]["service_id"] = "missing-service"
    assert any("must reference a declared service" in error for error in validate_policy(data))


def test_rejects_non_object_manifest_without_crashing() -> None:
    assert validate_policy([]) == ["manifest root must be an object"]


def test_rejects_unhashable_enum_values_without_crashing() -> None:
    data = manifest()
    data["services"][0]["kind"] = []
    data["services"][0]["criticality"] = {}
    errors = validate_policy(data)
    assert any(".kind is unsupported" in error for error in errors)
    assert any(".criticality is unsupported" in error for error in errors)


def test_rejects_timezone_naive_verification_timestamp() -> None:
    data = manifest()
    data["recovery"][0]["last_verification"] = "2026-12-01T00:00:00"
    assert any("last_verification" in error for error in validate_policy(data))
