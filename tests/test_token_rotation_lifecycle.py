"""Regression coverage for the consolidated token-rotation lifecycle."""

from __future__ import annotations

import importlib.util
from datetime import datetime, timezone
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
ROTATE_WORKFLOW = (ROOT / ".github/workflows/rotate-token.yml").read_text()
HEALTH_WORKFLOW = (ROOT / ".github/workflows/token-health.yml").read_text()
MONITOR_SCRIPT = (ROOT / "scripts/token-monitor.sh").read_text()
ROTATE_SCRIPT = (ROOT / "scripts/rotate-token.sh").read_text()


def load_cleanup_module():
    path = ROOT / "scripts/post-rotation-cleanup.py"
    spec = importlib.util.spec_from_file_location("post_rotation_cleanup", path)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def test_rotation_workflow_is_fail_closed_until_secure_handoff_exists():
    assert not (ROOT / ".github/workflows/cancel-post-rotation.yml").exists()
    assert "workflow_dispatch:" in ROTATE_WORKFLOW
    assert "secure-handoff-required:" in ROTATE_WORKFLOW
    assert "exit 1" in ROTATE_WORKFLOW
    assert "scripts/post-rotation-cleanup.py" not in ROTATE_WORKFLOW
    assert "secrets." not in ROTATE_WORKFLOW
    assert "inputs:" not in ROTATE_WORKFLOW


def test_cleanup_runs_only_after_successful_rotation_job():
    cleanup = load_cleanup_module()
    cutoff = datetime(2026, 8, 21, 12, 0, tzinfo=timezone.utc)
    base = {"id": 10, "event": "schedule", "created_at": "2026-08-21T11:59:00Z"}
    assert cleanup.should_cancel(
        base, current_run_id=99, rotation_started=cutoff
    ) == (True, "pre-rotation")
    assert cleanup.should_cancel(
        {**base, "event": "workflow_dispatch"},
        current_run_id=99,
        rotation_started=cutoff,
    ) == (False, "manual-dispatch")
    assert cleanup.should_cancel(
        {**base, "id": 99}, current_run_id=99, rotation_started=cutoff
    ) == (False, "rotation-run")
    assert cleanup.should_cancel(
        {**base, "created_at": "2026-08-21T12:00:00Z"},
        current_run_id=99,
        rotation_started=cutoff,
    ) == (False, "post-rotation")


def test_rotation_workflow_has_no_secret_input_or_rotation_side_effects():
    assert "token_value:" not in ROTATE_WORKFLOW
    assert "inputs." not in ROTATE_WORKFLOW
    assert "secrets." not in ROTATE_WORKFLOW
    assert "gh secret set" not in ROTATE_WORKFLOW
    assert "scripts/rotate-token.sh" not in ROTATE_WORKFLOW
    assert "exit 1" in ROTATE_WORKFLOW


def test_standalone_rotation_script_is_a_fail_closed_guard():
    assert "Credential rotation is disabled" in ROTATE_SCRIPT
    assert "exit 1" in ROTATE_SCRIPT
    assert "TOKEN_VALUE" not in ROTATE_SCRIPT
    assert "GH_TOKEN" not in ROTATE_SCRIPT
    assert "curl " not in ROTATE_SCRIPT
    assert "gh secret set" not in ROTATE_SCRIPT
    assert "git -C" not in ROTATE_SCRIPT


def test_remaining_helper_secret_values_use_stdin_and_rotation_guard_is_inert():
    notebooklm_script = (ROOT / "scripts/refresh-notebooklm-auth.sh").read_text()
    runbook = (ROOT / "DOCS/runbooks.md").read_text()
    agents = (ROOT / "AGENTS.md").read_text()

    assert "gh secret set" not in ROTATE_SCRIPT
    assert "curl " not in ROTATE_SCRIPT
    assert "TOKEN_VALUE" not in ROTATE_SCRIPT
    assert "| gh secret set NOTEBOOKLM_AUTH_JSON --repo \"$REPO\"" in notebooklm_script
    for content in (notebooklm_script, MONITOR_SCRIPT, runbook, agents):
        assert "gh secret set --body -" not in content
        assert "--repo %s --body -" not in content


def test_health_monitor_has_one_reconciliation_path_and_consistent_defaults():
    assert 'WARN_DAYS: ${{ inputs.warn_days || \'45\' }}' in HEALTH_WORKFLOW
    assert "- name: Reconcile alert issue" in HEALTH_WORKFLOW
    assert "gh issue edit" in HEALTH_WORKFLOW
    assert "gh issue comment" not in HEALTH_WORKFLOW
    assert 'workflows:\n      - "Rotate Secret Token"' in HEALTH_WORKFLOW
    assert "github.event.workflow_run.conclusion == 'success'" in HEALTH_WORKFLOW


def test_monitor_reports_invalid_gitlab_tokens_and_writes_full_issue_body():
    assert 'echo "invalid (HTTP ${http_code})"' in MONITOR_SCRIPT
    assert 'echo "## Token Monitor Alert"' in MONITOR_SCRIPT
    assert "top-level alert accurate" in MONITOR_SCRIPT
    assert 'WARN_DAYS="${WARN_DAYS:-45}"' in MONITOR_SCRIPT
    assert "cannot authenticate its own replacement" in MONITOR_SCRIPT


def test_template_profiles_receive_integrated_cleanup_script():
    manifest = (ROOT / "config/template-manifest.yml").read_text()
    assert manifest.count("scripts/post-rotation-cleanup.py") == 4
    assert "cancel-post-rotation.yml" not in manifest


def test_priority_tiers_have_one_source_of_truth():
    reserve = (ROOT / "scripts/quota-reserve.sh").read_text()
    assert "WORKFLOW_TIER[" not in reserve
    assert 'TIERS_FILE="${SCRIPT_DIR}/../config/workflow-priority-tiers.yml"' in reserve
