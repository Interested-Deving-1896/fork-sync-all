import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CLI = ROOT / "scripts" / "operation_lifecycle_cli.py"


def request(budget_state):
    revision = "a" * 40
    return {
        "mode": "preflight",
        "operation": {
            "schema_version": "1.0",
            "operation_id": "budget-op",
            "operation_type": "build",
            "target": "owner/repo",
            "revision": revision,
            "acceptance_criteria": ["tests-pass"],
            "policy": {"required_evidence": ["source_revision"]},
        },
        "evidence": [{
            "evidence_id": "source",
            "kind": "source_revision",
            "status": "observed",
            "source": "git-fixture",
            "revision": revision,
            "locator": "commit:" + revision,
        }],
        "budget_check": {
            "provider": "ona",
            "task": "quick-question",
            "state": budget_state,
        },
    }


def run(payload):
    return subprocess.run(
        [sys.executable, str(CLI)], input=json.dumps(payload), text=True,
        capture_output=True, check=False,
    )


def test_preflight_uses_budget_governor_and_warns_on_unattested_snapshot():
    state = {
        "version": 1,
        "provider": "ona",
        "unit": "ocu",
        "mode": "ready",
        "observation": {
            "available_units": 100,
            "observed_at": datetime.now(timezone.utc).isoformat(),
            "source": "test-fixture",
        },
    }
    result = run(request(state))
    assert result.returncode == 0, result.stderr
    evaluated = json.loads(result.stdout)
    assert evaluated["budget_decision"]["allowed"] is True
    assert evaluated["budget_decision"]["authority"]["state_mutated"] is False
    assert evaluated["status"] == "ready_with_warnings"
    assert any("source authenticity" in item for item in evaluated["warnings"])


def test_preflight_blocks_when_budget_observation_is_missing():
    result = run(request(None))
    assert result.returncode == 0, result.stderr
    evaluated = json.loads(result.stdout)
    assert evaluated["budget_decision"]["allowed"] is False
    assert evaluated["budget_decision"]["reason"] == "unknown-observation"
    assert evaluated["status"] == "blocked"
    assert any("agent budget admission denied" in item for item in evaluated["blockers"])


def test_postflight_rejects_budget_check():
    payload = request(None)
    payload["mode"] = "postflight"
    result = run(payload)
    assert result.returncode == 2
    assert "only valid for preflight" in json.loads(result.stderr)["error"]
