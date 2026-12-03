"""Regression tests for notification-inbox safety boundaries."""

from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[1]
TRIAGE_SCRIPT = REPO_ROOT / "scripts" / "notify-triage-ids.py"
POLICY_SCRIPT = REPO_ROOT / "scripts" / "includes" / "notification-policy.sh"
NOTIFICATIONS_SCRIPT = REPO_ROOT / "scripts" / "notifications.sh"


def run_triage(tmp_path: Path, notifications: object) -> subprocess.CompletedProcess[str]:
    input_file = tmp_path / "notifications.json"
    input_file.write_text(json.dumps(notifications))
    return subprocess.run(
        ["python3", str(TRIAGE_SCRIPT), str(input_file)],
        capture_output=True,
        text=True,
        check=False,
    )


def notification(notification_id: str, owner: str, title: str) -> dict[str, object]:
    return {
        "id": notification_id,
        "repository": {"full_name": f"{owner}/repo"},
        "subject": {"title": title, "type": "CheckSuite"},
        "reason": "ci_activity",
    }


def test_triage_accepts_narrow_safe_pattern_in_managed_owner(tmp_path: Path) -> None:
    result = run_triage(
        tmp_path,
        [notification("101", "Interested-Deving-1896", "Sync btrfs-devel Branches")],
    )
    assert result.returncode == 0
    assert result.stdout.strip() == "101"


def test_triage_rejects_generic_workflow_titles(tmp_path: Path) -> None:
    titles = ["CI", "Build", "Checks", "Quota", "Critical Deploy"]
    result = run_triage(
        tmp_path,
        [
            notification(str(index), "Interested-Deving-1896", title)
            for index, title in enumerate(titles, start=1)
        ],
    )
    assert result.returncode == 0
    assert result.stdout == ""


def test_triage_never_mutates_unmanaged_owner(tmp_path: Path) -> None:
    result = run_triage(
        tmp_path,
        [notification("202", "unrelated-owner", "dependabot: bump a dependency")],
    )
    assert result.returncode == 0
    assert result.stdout == ""


def test_triage_rejects_invalid_payload(tmp_path: Path) -> None:
    result = run_triage(tmp_path, {"message": "Bad credentials"})
    assert result.returncode != 0
    assert "expected a JSON list" in result.stderr


def run_policy(command: str, env: dict[str, str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["bash", "-c", f'source "{POLICY_SCRIPT}"; {command}'],
        env={**os.environ, **env},
        capture_output=True,
        text=True,
        check=False,
    )


def test_resolver_policy_ignores_human_notifications() -> None:
    result = run_policy(
        'notification_is_ci_candidate "mention" "Issue"',
        {},
    )
    assert result.returncode != 0


def test_resolver_policy_enforces_owner_and_repo_scope() -> None:
    env = {
        "SCAN_OWNERS": "Interested-Deving-1896 OpenOS-Project-OSP",
        "OSP_REPOS_OVERRIDE": "allowed-repo",
        "REPO_FILTER": "",
    }
    assert run_policy(
        'notification_repo_in_scope "Interested-Deving-1896/allowed-repo"', env
    ).returncode == 0
    assert run_policy(
        'notification_repo_in_scope "Interested-Deving-1896/other-repo"', env
    ).returncode != 0
    assert run_policy(
        'notification_repo_in_scope "unrelated-owner/allowed-repo"', env
    ).returncode != 0


def test_cli_reports_mark_all_api_failure() -> None:
    command = (
        f'GH_TOKEN=fake source "{NOTIFICATIONS_SCRIPT}"; '
        '_api_put() { return 1; }; mark_read ""'
    )
    result = subprocess.run(
        ["bash", "-c", command], capture_output=True, text=True, check=False
    )
    assert result.returncode != 0
    assert "Failed to mark all notifications as read" in result.stderr


def test_resolver_workflow_checks_out_before_sourcing_scripts() -> None:
    workflow = (REPO_ROOT / ".github" / "workflows" / "resolve-failures.yml").read_text()
    resolve_job = workflow.index("  resolve:")
    checkout = workflow.index("actions/checkout@", resolve_job)
    source = workflow.index("source scripts/includes/fsa-mode.sh", resolve_job)
    assert checkout < source


def test_cli_denies_all_unprotected_mutation_surfaces() -> None:
    script = NOTIFICATIONS_SCRIPT.read_text()
    assert "Notification state changes are disabled until canonical #1011 authorization is integrated." in script
    assert 'if [[ "$MODE" == "tui" || "$SERVE" == "true" ]]' in script


def test_api_triage_adapter_fails_closed_without_global_gate() -> None:
    adapter = (REPO_ROOT / "fsa-api" / "core" / "adapters" / "notifications" / "triage.sh").read_text()
    assert 'DRY_RUN="${BODY_dry_run:-true}"' in adapter
    assert "notification acknowledgement is disabled until canonical #1011 authorization is integrated" in adapter


def test_clear_workflow_cannot_disable_dry_run() -> None:
    clearer = (REPO_ROOT / ".github" / "workflows" / "clear-notifications.yml").read_text()
    assert 'DRY_RUN: "true"' in clearer
    assert 'DRY_RUN: ${{ inputs.dry_run }}' not in clearer


def test_notification_web_proxy_is_loopback_only() -> None:
    script = NOTIFICATIONS_SCRIPT.read_text()
    assert "HTTPServer(('127.0.0.1', PORT)" in script
    assert "HTTPServer(('', PORT)" not in script


def test_global_clear_workflows_are_dry_run_first_and_confirmed() -> None:
    manager = (REPO_ROOT / ".github" / "workflows" / "notify-manager.yml").read_text()
    clearer = (REPO_ROOT / ".github" / "workflows" / "clear-notifications.yml").read_text()

    assert 'default: "list"' in manager
    assert "confirm_all" in manager
    assert "default: repository" in clearer
    assert "scope=all requires confirm_all=true" in clearer


def test_retired_bootstrap_triggers_has_no_active_registrations() -> None:
    assert not (
        REPO_ROOT / ".github" / "workflows" / "bootstrap-triggers.yml"
    ).exists()
    for relative_path in (
        "config/workflow-priority-tiers.yml",
        "config/workflow-quota-costs.yml",
        "config/workflow-sync.yml",
        "scripts/generate-workflow-triggers-doc.py",
        "scripts/sync-template.sh",
    ):
        content = (REPO_ROOT / relative_path).read_text()
        assert "bootstrap-triggers" not in content

def test_resolver_script_forces_dry_run_even_when_caller_requests_live_mode() -> None:
    script = (REPO_ROOT / "scripts" / "resolve-failures.sh").read_text()
    assert 'DRY_RUN="true"' in script
    assert 'DRY_RUN="${DRY_RUN:-false}"' not in script
    assert "no verified canonical #1011 authorization context" in script



def test_pre_mirror_gate_never_dispatches_resolver_without_global_gate() -> None:
    script = (REPO_ROOT / "scripts" / "pre-mirror-ci-gate.sh").read_text()
    workflow = (REPO_ROOT / ".github" / "workflows" / "pre-mirror-ci-gate.yml").read_text()
    assert 'DRY_RUN="true"' in script
    assert "dispatch-and-wait.sh" not in script
    assert "Resolver dispatch is blocked until canonical #1011 authorization" in script
    assert "actions: read" in workflow
    assert "actions: write" not in workflow
    assert "DRY_RUN: 'true'" in workflow
    assert "default: true" in workflow
    assert "SCAN_COMPLETE=true" in script
    assert "CI inventory is incomplete; mirror is blocked" in script
    assert "total_count" in script
    assert "Repository inventory is empty; blocking mirror." in script
    assert "not isinstance(total, int)" in script


def test_all_notification_acknowledgement_writers_remain_forced_to_dry_run() -> None:
    """Static guard for every currently identified direct notification writer."""
    resolver = (REPO_ROOT / "scripts" / "resolve-failures.sh").read_text()
    manager = (REPO_ROOT / ".github" / "workflows" / "notify-manager.yml").read_text()
    clearer = (REPO_ROOT / ".github" / "workflows" / "clear-notifications.yml").read_text()
    cli = NOTIFICATIONS_SCRIPT.read_text()
    adapter = (REPO_ROOT / "fsa-api" / "core" / "adapters" / "notifications" / "triage.sh").read_text()

    # Resolver script and workflow must not inherit a caller's live-mode request.
    assert 'DRY_RUN="true"' in resolver
    assert 'if [[ "$DRY_RUN" == "true" ]]' in resolver
    # Manager's direct PATCH path is retained for future gated work, but its
    # current workflow environment hard-codes dry-run.
    assert "DRY_RUN: 'true'" in manager
    assert 'if [[ "$DRY_RUN" == "true" ]]' in manager
    # Clear workflow likewise ignores the caller's dry_run input.
    assert 'DRY_RUN: "true"' in clearer
    assert 'DRY_RUN: ${{ inputs.dry_run }}' not in clearer
    # CLI mutation entry points and the API adapter fail closed.
    assert "Notification state changes are disabled until canonical #1011 authorization is integrated." in cli
    assert "notification acknowledgement is disabled until canonical #1011 authorization is integrated" in adapter


def test_notification_pollers_are_report_only_until_authorized() -> None:
    github_poller = (REPO_ROOT / ".github" / "workflows" / "notify-poller.yml").read_text()
    gitlab_ci = (REPO_ROOT / ".gitlab-ci.yml").read_text()
    assert "No remediation workflow was dispatched." in github_poller
    assert "Resolver dispatch is blocked until canonical #1011 authorization" in github_poller
    assert "Report-only mode: automatic resolver dispatch is blocked pending canonical #1011 authorization." in gitlab_ci

def test_cli_mutation_and_write_ui_modes_fail_closed_before_api_access() -> None:
    """Exercise the CLI guards without making any provider API requests."""
    env = {**os.environ, "GH_TOKEN": "test-token"}
    blocked_invocations = (
        ("--mark-read", "123"),
        ("--snooze", "123", "2"),
        ("--auto-triage",),
        ("--tui",),
        ("--serve",),
    )

    for arguments in blocked_invocations:
        result = subprocess.run(
            ["bash", str(NOTIFICATIONS_SCRIPT), *arguments],
            env=env,
            capture_output=True,
            text=True,
            check=False,
        )
        assert result.returncode != 0, arguments
        assert (
            "disabled until canonical #1011 authorization" in result.stderr
            or "write routes" in result.stderr
        ), (arguments, result.stderr)

