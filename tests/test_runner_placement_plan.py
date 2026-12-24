"""Safety and determinism tests for the plan-only placement simulator."""
from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "runner-placement-plan.py"
PROFILE_FILE = ROOT / "config" / "runner-profiles.yml"


def run_plan(tmp_path: Path, contracts, runners, now="2026-11-26T18:00:00Z"):
    contracts_path = tmp_path / "contracts.json"
    runners_path = tmp_path / "runners.json"
    contracts_path.write_text(json.dumps(contracts), encoding="utf-8")
    runners_path.write_text(json.dumps(runners), encoding="utf-8")
    result = subprocess.run(
        [sys.executable, str(SCRIPT), "--profiles", str(PROFILE_FILE),
         "--contracts", str(contracts_path), "--runners", str(runners_path), "--now", now],
        capture_output=True, text=True, check=False,
    )
    assert result.returncode == 0, result.stderr
    return json.loads(result.stdout)


def contract(engine_id="docs-a", priority=3):
    return {
        "engine_id": engine_id, "mode": "read-only", "profile": "documentation-analysis",
        "priority": priority, "submitted_at": "2026-11-26T17:00:00Z",
        "trust": "untrusted-code-safe", "side_effects": ["plan", "read", "analysis"],
        "credential_scope": "none",
        "resources": {"cpu_cores": 1, "memory_gib": 1, "disk_gib": 2, "accelerator": "none"},
    }


def runner(runner_id="runner-1", cpu=2):
    return {
        "runner_id": runner_id, "profile": "documentation-analysis", "online": True,
        "trust": "untrusted-code-safe", "isolation": "ephemeral", "architecture": "x86_64",
        "observed_at": "2026-11-26T17:59:00Z", "concurrency_total": 1, "concurrency_used": 0,
        "total_resources": {"cpu_cores": cpu, "memory_gib": 4, "disk_gib": 10, "accelerator": "none"},
        "available_resources": {"cpu_cores": cpu, "memory_gib": 4, "disk_gib": 10, "accelerator": "none"},
    }


def test_profile_catalogue_has_fail_closed_defaults_and_required_profiles():
    catalogue = yaml.safe_load(PROFILE_FILE.read_text(encoding="utf-8"))
    assert catalogue["default_profile"] == "unassigned"
    assert catalogue["unknown_capacity_policy"] == "defer"
    assert len(catalogue["profiles"]) == 8
    required = {
        "description", "provider", "runner_class", "labels", "architecture", "isolation",
        "trust", "network", "credential_scope", "side_effects", "resources", "concurrency", "fallback",
    }
    for profile in catalogue["profiles"].values():
        assert required <= profile.keys()
        assert profile["architecture"]
        assert profile["concurrency"] >= 1
        assert set(profile["resources"]) == {"cpu_cores", "memory_gib", "disk_gib", "accelerator"}


def test_places_only_with_fresh_compatible_capacity(tmp_path):
    result = run_plan(tmp_path, [contract()], [runner()])
    assert result["decisions"][0]["decision"] == "place"
    assert result["dispatch_performed"] is False
    assert result["runner_state_persisted"] is False


def test_stale_capacity_fails_closed(tmp_path):
    stale = runner()
    stale["observed_at"] = "2026-11-26T17:00:00Z"
    result = run_plan(tmp_path, [contract()], [stale])
    assert result["decisions"][0]["decision"] == "defer"
    assert result["decisions"][0]["reason"] == "stale-capacity"


def test_future_dated_observation_fails_closed(tmp_path):
    future = runner()
    future["observed_at"] = "2026-11-26T18:01:00Z"
    result = run_plan(tmp_path, [contract()], [future])
    assert result["decisions"][0]["decision"] == "defer"
    assert result["decisions"][0]["reason"] == "stale-capacity"


def test_missing_resource_dimensions_fail_closed(tmp_path):
    incomplete = runner()
    del incomplete["available_resources"]["memory_gib"]
    result = run_plan(tmp_path, [contract()], [incomplete])
    assert result["decisions"][0]["decision"] == "defer"
    assert result["decisions"][0]["reason"] == "no-compatible-capacity"


def test_concurrency_and_resources_are_not_overcommitted(tmp_path):
    requests = [contract("docs-a"), contract("docs-b")]
    result = run_plan(tmp_path, requests, [runner()])
    assert [item["decision"] for item in result["decisions"]] == ["place", "defer"]


def test_mutating_contract_requires_explicit_approval_and_scoped_write(tmp_path):
    item = contract()
    item.update({"mode": "mutating", "requires_approval": False, "credential_scope": "none"})
    result = run_plan(tmp_path, [item], [runner()])
    assert result["decisions"][0]["reason"] == "mutation-not-authorized"


def test_priority_uses_fsa_tiers_then_age_then_engine_id(tmp_path):
    requests = [contract("z", 2), contract("b", 1), contract("a", 1)]
    result = run_plan(tmp_path, requests, [runner("runner-a"), runner("runner-b")])
    assert [item["engine_id"] for item in result["decisions"]] == ["a", "b", "z"]


def test_security_profile_accepts_untrusted_input_without_credentials(tmp_path):
    item = contract("security-scan", 1)
    item.update({
        "profile": "security-isolated",
        "trust": "untrusted-input",
        "credential_scope": "none",
    })
    isolated_runner = runner()
    isolated_runner.update({
        "profile": "security-isolated",
        "trust": "untrusted-input",
        "isolation": "disposable-vm",
    })
    result = run_plan(tmp_path, [item], [isolated_runner])
    assert result["decisions"][0]["decision"] == "place"


def test_plan_is_repeatable_across_cycles_without_persisting_runner_state(tmp_path):
    requests = [contract("docs-b"), contract("docs-a")]
    observations = [runner("runner-b"), runner("runner-a")]
    first = run_plan(tmp_path, requests, observations)
    second = run_plan(tmp_path, requests, observations)
    assert first == second
    assert first["dispatch_performed"] is False
    assert first["runner_state_persisted"] is False
