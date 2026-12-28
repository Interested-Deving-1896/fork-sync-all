"""Offline regression checks for the #1011 writer-containment remediation."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

def read(path: str) -> str:
    return (ROOT / path).read_text(encoding="utf-8")

def test_vouch_onboard_has_no_public_issue_trigger_or_repository_writer():
    workflow = read(".github/workflows/vouch-onboard.yml")
    assert "\n  issues:" not in workflow
    assert "github.event_name == 'issues'" not in workflow
    assert "contents: read" in workflow
    assert "contents: write" not in workflow
    assert "git push origin main" not in workflow
    assert "Parse issue form" not in workflow

def test_vouch_manage_is_manual_and_report_only():
    workflow = read(".github/workflows/vouch-manage.yml")
    assert "issue_comment:" not in workflow
    assert "workflow_dispatch:" in workflow
    assert "contents: read" in workflow
    assert "contents: write" not in workflow
    assert "git push" not in workflow
    assert "gh pr create" not in workflow
    assert "issues/comments/" not in workflow
    assert "inputs.dry_run != true" in workflow

def test_codebase_sync_dry_run_dominates_force_and_live_gate_is_closed():
    script = read("fsa-api/core/adapters/codebase/sync.sh")
    assert 'BODY_dry_run:-true' in script
    assert "if force:" in script
    assert "force codebase sync is disabled" in script
    assert "live_authorized = False" in script
    assert "if dry_run or not live_authorized:" in script
    assert "if dry_run and not force:" not in script

def test_generic_workflow_adapter_is_plan_only():
    script = read("fsa-api/core/adapters/workflows/run.sh")
    assert 'BODY_dry_run:-true' in script
    assert '"action":"plan_only"' in script
    assert "live dispatch denied" in script
    assert script.index('"action":"plan_only"') < script.index("fsa_error \"live dispatch denied")

def test_deployment_adapter_is_plan_only():
    script = read("fsa-api/core/adapters/deployments/dispatch.sh")
    assert 'BODY_dry_run:-true' in script
    assert '"action":"plan_only"' in script
    assert "live deployment dispatch denied" in script

def test_gitlab_critical_deploy_cannot_enter_live_mode_or_fallback_to_plain_push():
    script = read("scripts/critical-deploy-gitlab.sh")
    assert 'DRY_RUN:-true' in script
    assert "if [[ \"$DRY_RUN\" != \"true\" ]]; then" in script
    assert "#1011 one-time writer authorization is not integrated" in script
    assert "refusing an unconditional push fallback" in script
    assert 'git push gitlab-critical "HEAD:refs/heads/${GL_BRANCH}" 2>&1' not in script

def test_gitlab_critical_workflow_defaults_are_safe():
    workflow = read(".github/workflows/critical-deploy-gitlab.yml")
    assert "push_to_gitlab:" in workflow
    assert "clear_pipelines:" in workflow
    assert "dry_run:" in workflow
    assert "DRY_RUN: ${{ inputs.dry_run }}" in workflow
    assert "default: true" in workflow
    assert "sentinel:\n    name: Runner Sentinel (disabled pending #1011 gate)\n    if: false" in workflow
    assert "deploy:\n    if: false" in workflow

def test_completion_router_is_disabled_and_has_read_only_actions_permission():
    workflow = read(".github/workflows/workflow-completion-router.yml")
    assert "actions: read" in workflow
    assert "actions: write" not in workflow
    assert "if: false # Dispatches workflows and writes a cursor variable" in workflow
    assert "secrets.SYNC_TOKEN" not in workflow
