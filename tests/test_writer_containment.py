"""Offline regression checks for the #1011 writer-containment remediation."""
import ast
from pathlib import Path
import subprocess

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


def test_github_critical_deploy_is_disabled_and_writer_script_fails_closed():
    workflow = read(".github/workflows/critical-deploy.yml")
    script = read("scripts/critical-deploy-github.sh")
    assert "actions: read" in workflow
    assert "contents: read" in workflow
    assert "deploy:\\n    if: false" in workflow
    assert "sentinel:\\n    name: Runner Sentinel (disabled pending #1011 gate)\\n    if: false" in workflow
    assert 'DRY_RUN="${DRY_RUN:-true}"' in script
    assert "Refusing live GitHub critical deployment" in script


def test_queue_manager_is_read_only_and_live_cancellation_is_denied():
    workflow = read(".github/workflows/queue-manager.yml")
    script = read("scripts/queue-manager.sh")
    assert "actions: read" in workflow
    assert "actions: write" not in workflow
    assert "github.token" in workflow
    assert "secrets.SYNC_TOKEN" not in workflow
    assert "default: true" in workflow
    assert "Refusing live queue cancellation" in script
    assert 'DRY_RUN="${DRY_RUN:-true}"' in script


def test_flush_sentinel_clear_mode_is_report_only_by_default():
    script = read("scripts/flush-sentinel.sh")
    assert 'DRY_RUN="${DRY_RUN:-true}"' in script
    assert 'MODE="${1:-clear}"' in script
    assert "Refusing live queue clear" in script


def test_fork_and_mirror_scripts_cannot_write_or_force():
    forks = read("scripts/sync-all-forks.sh")
    mirror = read("scripts/mirror-to-osp.sh")
    assert 'DRY_RUN="${DRY_RUN:-true}"' in forks
    assert "Refusing live fork synchronization" in forks
    assert "Refusing force fork synchronization" in forks
    assert 'DRY_RUN="${DRY_RUN:-true}"' in mirror
    assert "Refusing live mirror propagation" in mirror
    assert "Refusing force mirror mode" in mirror


def test_quota_monitor_is_read_only_and_cannot_dispatch():
    workflow = read(".github/workflows/quota-monitor.yml")
    script = read("scripts/quota-monitor.sh")
    assert "actions: read" in workflow
    assert "actions: write" not in workflow
    assert "github.token" in workflow
    assert "secrets.SYNC_TOKEN" not in workflow
    assert "default: true" in workflow
    assert "Refusing quota-recovery dispatch" in script


def test_token_rotation_and_post_rotation_cleanup_are_disabled():
    workflow = read(".github/workflows/rotate-token.yml")
    assert "token_value:" not in workflow
    assert "rotate:\\n    if: false" in workflow
    assert "cleanup:\\n    if: false" in workflow
    assert "actions: write" not in workflow
    assert "contents: write" not in workflow


def test_git_platform_sync_cannot_write_or_force():
    workflow = read(".github/workflows/git-platform-sync.yml")
    script = read("scripts/git-platform-sync.sh")
    assert "default: true" in workflow
    assert "DRY_RUN: ${{ inputs.dry_run || 'true' }}" in workflow
    assert 'DRY_RUN="${DRY_RUN:-true}"' in script
    assert "Refusing live cross-platform synchronization" in script
    assert "Refusing force platform synchronization" in script


def test_onboard_repo_is_disabled_and_script_denies_live_writes():
    workflow = read(".github/workflows/onboard-repo.yml")
    script = read("scripts/onboard-repo.sh")
    assert "onboard:\\n    if: false" in workflow
    assert "default: true" in workflow
    assert 'DRY_RUN="${DRY_RUN:-true}"' in script
    assert "Refusing live repository onboarding" in script


def test_osp_mirror_setup_and_secret_writes_are_disabled():
    workflow = read(".github/workflows/setup-osp-mirrors.yml")
    script = read("scripts/setup-osp-mirrors.sh")
    assert "setup:\\n    if: false" in workflow
    assert "default: true" in workflow
    assert 'DRY_RUN="${DRY_RUN:-true}"' in script
    assert "Refusing live OSP mirror setup" in script


def test_repository_import_creation_and_mirroring_are_disabled():
    workflow = read(".github/workflows/import-repo.yml")
    script = read("scripts/import-repo.sh")
    assert "import:\\n    if: false" in workflow
    assert "contents: read" in workflow
    assert "contents: write" not in workflow
    assert "LIVE_IMPORTS_ENABLED=false" in script
    assert "Refusing live repository import" in script


def test_shared_dispatch_helper_denies_live_workflow_dispatch():
    script = read("scripts/dispatch-and-wait.sh")
    assert "FSA_GLOBAL_DISPATCH_GATE_READY=false" in script
    assert "live workflow dispatch denied" in script
    assert script.index("DISPATCH_VALIDATE_ONLY") < script.index("FSA_GLOBAL_DISPATCH_GATE_READY=false")
    assert script.index("FSA_GLOBAL_DISPATCH_GATE_READY=false") < script.index('BEFORE_TS=')


def test_flush_lifecycle_and_watchdog_jobs_are_disabled():
    lifecycle = read(".github/workflows/flush-lifecycle.yml")
    watchdog = read(".github/workflows/flush-active-watchdog.yml")
    assert "actions: read" in lifecycle
    assert "lifecycle:\\n    if: false" in lifecycle
    assert "flush:\\n    name: Run Full Chain Flush\\n    needs: lifecycle\\n    if: false" in lifecycle
    assert "release:\\n    name: Release Flush Lease\\n    needs: [lifecycle, flush]\\n    if: false" in lifecycle
    assert "clear-flush-active:\\n    if: false" in watchdog
    assert "actions: read" in watchdog


def test_full_chain_flush_has_no_executable_jobs():
    workflow = read(".github/workflows/full-chain-flush.yml")
    assert "actions: read" in workflow
    lines = workflow.splitlines()
    jobs = ("plan", "source_phase", "content_phase", "readme_finish_phase",
            "enrichment_phase", "source_mirror_phase", "mirror_phase",
            "gitlab_mirror_phase", "reconcile_phase", "post_reconcile_phase",
            "publish_phase", "deploy_phase", "finalize")
    for job in jobs:
        start = lines.index(f"  {job}:")
        end = next((i for i in range(start + 1, len(lines))
                    if lines[i].startswith("  ") and not lines[i].startswith("    ")
                    and lines[i].endswith(":")), len(lines))
        block = "\\n".join(lines[start:end])
        assert "if: false" in block


def test_embedded_python_in_codebase_sync_parses():
    source = read("fsa-api/core/adapters/codebase/sync.sh")
    marker = "python3 - << PYEOF\\n"
    assert marker in source
    embedded = source.split(marker, 1)[1].split("\\nPYEOF", 1)[0]
    ast.parse(embedded)


def test_modified_writer_shell_scripts_parse():
    paths = (
        "scripts/critical-deploy-github.sh",
        "scripts/critical-deploy-gitlab.sh",
        "scripts/dispatch-and-wait.sh",
        "scripts/flush-sentinel.sh",
        "scripts/git-platform-sync.sh",
        "scripts/import-repo.sh",
        "scripts/mirror-to-osp.sh",
        "scripts/onboard-repo.sh",
        "scripts/queue-manager.sh",
        "scripts/quota-monitor.sh",
        "scripts/setup-osp-mirrors.sh",
        "scripts/sync-all-forks.sh",
        "fsa-api/core/adapters/codebase/sync.sh",
        "fsa-api/core/adapters/deployments/dispatch.sh",
        "fsa-api/core/adapters/workflows/run.sh",
    )
    for path in paths:
        result = subprocess.run(
            ["bash", "-n", str(ROOT / path)],
            capture_output=True,
            text=True,
            check=False,
        )
        assert result.returncode == 0, f"{path}: {result.stderr}"
