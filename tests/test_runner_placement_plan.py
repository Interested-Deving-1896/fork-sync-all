"""Safety and determinism tests for the plan-only placement simulator."""
from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "runner-placement-plan.py"


def run_plan(tmp_path: Path, contracts, runners, now="2026-11-26T18:00:00Z"):
    contracts_path = tmp_path / "contracts.json"
    runners_path = tmp_path / "runners.json"
    contracts_path.write_text(json.dumps(contracts), encoding="utf-8")
    runners_path.write_text(json.dumps(runners), encoding="utf-8")
    result = subprocess.run(
        [sys.executable, str(SCRIPT), "--profiles", str(ROOT / "config/runner-profiles.yml"),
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


def test_concurrency_and_resources_are_not_overcommitted(tmp_path):
    requests = [contract("docs-a"), contract("docs-b")]
    result = run_plan(tmp_path, requests, [runner()])
    assert [item["decision"] for item in result["decisions"]] == ["place", "defer"]


def test_mutating_contract_requires_explicit_approval_and_scoped_write(tmp_path):
    item = contract()
    item.update({"mode": "mutating", "requires_approval": False, "credential_scope": "none"})
    result = run_plan(tmp_path, [item], [runner()])
    assert result["decisions"][0]["reason"] == "mutation-not-authorized"


def test_output_order_is_priority_then_age_then_engine_id(tmp_path):
    requests = [contract("z", 2), contract("b", 1), contract("a", 1)]
    result = run_plan(tmp_path, requests, [runner("runner-a"), runner("runner-b")])
    assert [item["engine_id"] for item in result["decisions"]] == ["a", "b", "z"]
