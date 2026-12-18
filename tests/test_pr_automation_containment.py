from pathlib import Path
import os
import subprocess

import yaml


ROOT = Path(__file__).resolve().parents[1]
CONTAINED_WORKFLOWS = (
    ".github/workflows/pr-automation.yml",
    ".github/workflows/pre-flush-prep.yml",
    ".github/workflows/sync-fsa-forks.yml",
    ".github/workflows/auto-merge-prs.yml",
    ".github/workflows/cleanup-branches.yml",
    ".github/workflows/labeler.yml",
    ".github/workflows/merge-ready-prs.yml",
    ".github/workflows/rebase-prs.yml",
    ".github/workflows/upstream-commits.yml",
    ".github/workflows/upstream-prs.yml",
    ".github/workflows/vouch-check-pr.yml",
    ".github/workflows/ota-opt-in.yml",
    ".github/workflows/pin-manager.yml",
    ".github/workflows/ota-release.yml",
)
READ_ONLY_PR_WORKFLOWS = (
    ".github/workflows/pr-gate.yml",
    ".github/workflows/a11y-pr-gate.yml",
)


ADDITIONAL_WRITER_WORKFLOWS = (
    ".github/workflows/critical-deploy-github-ooc.yml",
    ".github/workflows/critical-deploy-github-osp.yml",
    ".github/workflows/critical-deploy-gitlab.yml",
    ".github/workflows/critical-deploy.yml",
    ".github/workflows/delete-stale-repos.yml",
    ".github/workflows/cleanup-pollution.yml",
    ".github/workflows/mirror-orgs-watchdog.yml",
    ".github/workflows/mirror-artifacts.yml",
    ".github/workflows/mirror-ghcr.yml",
    ".github/workflows/mirror-flatpak.yml",
    ".github/workflows/mirror-pypi.yml",
    ".github/workflows/mirror-releases.yml",
    ".github/workflows/mirror-rpm.yml",
    ".github/workflows/queue-manager.yml",
    ".github/workflows/flush-lifecycle.yml",
    ".github/workflows/manage-repo-settings.yml",
    ".github/workflows/sync-to-gitlab-variant.yml",
    ".github/workflows/sync-upstream-mirrors.yml",
    ".github/workflows/sync-upstream-sources.yml",
    ".github/workflows/sync-forks.yml",
    ".github/workflows/sync-in.yml",
    ".github/workflows/sync-registered-imports.yml",
    ".github/workflows/sync-registry-backend.yml",
    ".github/workflows/sync-registry-sources.yml",
    ".github/workflows/vouch-manage.yml",
    ".github/workflows/vouch-onboard.yml",
    ".github/workflows/quota-reserve.yml",
    ".github/workflows/rate-limit-rerun.yml",
    ".github/workflows/workflow-completion-router.yml",
    ".github/workflows/push-kernel-content.yml",
    ".github/workflows/add-mirror-repo.yml",
    ".github/workflows/setup-osp-mirrors.yml",
    ".github/workflows/git-platform-sync.yml",
    ".github/workflows/sync-ona-projects.yml",
    ".github/workflows/sync-kde-groups-mirrors.yml",
    ".github/workflows/sync-kde-neon-mirrors.yml",
    ".github/workflows/sync-pieroproietti-forks.yml",
    ".github/workflows/sync-pieroproietti-gl-forks.yml",
    ".github/workflows/sync-shell-tools.yml",
    ".github/workflows/sync-btrfs-devel-branches.yml",
    ".github/workflows/reconcile-org-refs.yml",
    ".github/workflows/reconcile-identity-assets.yml",
    ".github/workflows/vouch-sync-codeowners.yml",
)

DISABLED_WRITER_SCRIPTS = (
    "scripts/pr-automation.sh",
    "scripts/auto-merge-prs.sh",
    "scripts/merge-ready-prs.sh",
    "scripts/rebase-prs.sh",
    "scripts/vouch-check-pr.sh",
    "scripts/upstream-prs.sh",
    "scripts/upstream-commits.sh",
    "scripts/cleanup-branches.sh",
    "scripts/pre-flush-prep.sh",
    "scripts/sync-fsa-forks.sh",
    "scripts/mirror-orgs.sh",
)
DISABLED_SCRIPT_CONTENT = """#!/usr/bin/env bash
# TEMPORARY FAIL-CLOSED CONTAINMENT:
# Provider mutations are disabled pending independent review and an operation-bound
# authorization decision under FSA #1011. This guard intentionally precedes all
# environment checks, token handling, helper sourcing, and provider/API calls.
printf '%s\\n' '[FSA #1011] This writer entrypoint is disabled; no provider operations were performed.' >&2
exit 1
"""


class UniqueKeyLoader(yaml.SafeLoader):
    def construct_mapping(self, node, deep=False):
        mapping = {}
        for key_node, value_node in node.value:
            key = self.construct_object(key_node, deep=deep)
            if key in mapping:
                raise ValueError(f"duplicate YAML key: {key!r}")
            mapping[key] = self.construct_object(value_node, deep=deep)
        return mapping


def load_workflow(path: str) -> dict:
    return yaml.load((ROOT / path).read_text(), Loader=UniqueKeyLoader)



def test_validate_config_pr_detection_uses_trusted_base_and_no_pat():
    path = ".github/workflows/validate-config.yml"
    workflow = load_workflow(path)
    assert workflow["permissions"].get("contents") == "read"
    content = (ROOT / path).read_text()
    assert "ref: ${{ github.event.pull_request.base.sha || github.sha }}" in content
    assert "persist-credentials: false" in content
    assert "GH_TOKEN: ${{ github.token }}" in content
    assert "secrets.SYNC_TOKEN" not in content

def test_containment_workflows_parse_without_duplicate_keys():
    for path in CONTAINED_WORKFLOWS:
        workflow = load_workflow(path)
        assert isinstance(workflow, dict), path
        assert isinstance(workflow.get("jobs"), dict), path


def test_every_contained_workflow_job_is_disabled():
    for path in CONTAINED_WORKFLOWS:
        jobs = load_workflow(path)["jobs"]
        assert jobs, path
        for job_id, job in jobs.items():
            assert job.get("if") is False, f"{path}: {job_id} must remain fail-closed"


def test_no_trigger_level_if_conditions_are_used_as_quarantine():
    for path in CONTAINED_WORKFLOWS:
        workflow = load_workflow(path)
        triggers = workflow.get("on", workflow.get(True, {}))
        if isinstance(triggers, dict):
            assert all("if" not in event for event in triggers.values() if isinstance(event, dict)), path
        else:
            assert isinstance(triggers, list), path
            assert all(not (isinstance(event, dict) and "if" in event) for event in triggers), path


def test_automatic_merge_entrypoints_remain_disabled():
    for path in (
        ".github/workflows/pr-automation.yml",
        ".github/workflows/auto-merge-prs.yml",
        ".github/workflows/merge-ready-prs.yml",
    ):
        workflow = load_workflow(path)
        assert all(job.get("if") is False for job in workflow["jobs"].values()), path
        assert all(value == "none" for value in workflow.get("permissions", {}).values()), path

    # Upstream PR creation is a separate provider-write path, not a merge
    # entrypoint. It is covered by the general quarantine and writer-script
    # tests above; do not conflate its read-only token permissions with merge.
    upstream_prs = load_workflow(".github/workflows/upstream-prs.yml")
    assert all(job.get("if") is False for job in upstream_prs["jobs"].values())
    assert all(value != "write" for value in upstream_prs.get("permissions", {}).values())


def test_merge_workflows_have_no_latent_steps_credentials_or_checkout():
    for path in (
        ".github/workflows/auto-merge-prs.yml",
        ".github/workflows/merge-ready-prs.yml",
    ):
        workflow = load_workflow(path)
        # The job-level false condition is the execution boundary; latent
        # writer steps remain unreachable and must not be dispatched manually.
        assert all(job.get("if") is False for job in workflow["jobs"].values()), path
        for job in workflow["jobs"].values():
            assert job.get("steps") == [
                {
                    "name": "Inert quarantine placeholder",
                    "run": (
                        'echo "FSA #1011: automatic merge is disabled."'
                        if path.endswith("auto-merge-prs.yml")
                        else 'echo "FSA #1011: merge-ready automation is disabled."'
                    ),
                }
            ], path
        assert all(value == "none" for value in workflow.get("permissions", {}).values()), path


def test_remaining_pr_checks_have_no_write_permissions_or_secrets():
    for path in READ_ONLY_PR_WORKFLOWS:
        workflow = load_workflow(path)
        permissions = workflow.get("permissions", {})
        assert all(value != "write" for value in permissions.values()), path
        content = (ROOT / path).read_text()
        assert "secrets." not in content, path
        if path.endswith("a11y-pr-gate.yml"):
            assert "persist-credentials: false" in content


def test_writer_scripts_are_exact_credential_free_noop_entrypoints():
    for path in DISABLED_WRITER_SCRIPTS:
        script = ROOT / path
        assert script.read_text() == DISABLED_SCRIPT_CONTENT, path
        result = subprocess.run(
            ["bash", str(script)],
            cwd=ROOT,
            env={"PATH": os.environ.get("PATH", "")},
            capture_output=True,
            text=True,
            check=False,
        )
        assert result.returncode == 1, path
        assert result.stdout == "", path
        assert "disabled" in result.stderr.lower(), path
        assert "no provider operations" in result.stderr.lower(), path


def test_pr_automation_quarantine_has_no_checkout_secrets_or_provider_script():
    path = ".github/workflows/pr-automation.yml"
    workflow = load_workflow(path)
    assert all(job.get("if") is False for job in workflow["jobs"].values())
    assert all(value == "none" for value in workflow.get("permissions", {}).values())
    content = (ROOT / path).read_text()
    assert "actions/checkout" not in content
    assert "secrets." not in content
    assert "scripts/pr-automation.sh" not in content


def test_pre_flush_and_fork_sync_workflows_are_credential_free_quarantines():
    for path in (
        ".github/workflows/pre-flush-prep.yml",
        ".github/workflows/sync-fsa-forks.yml",
    ):
        workflow = load_workflow(path)
        assert all(job.get("if") is False for job in workflow["jobs"].values()), path
        assert all(value == "none" for value in workflow.get("permissions", {}).values()), path
        # Job-level false conditions and empty permissions prevent execution.


def test_additional_scheduled_and_dispatch_writers_are_quarantined():
    for path in (
        ".github/workflows/ota-opt-in.yml",
        ".github/workflows/pin-manager.yml",
        ".github/workflows/ota-release.yml",
    ):
        workflow = load_workflow(path)
        assert all(job.get("if") is False for job in workflow["jobs"].values()), path
        assert all(value == "none" for value in workflow.get("permissions", {}).values()), path
        content = (ROOT / path).read_text()
        assert "secrets." not in content, path
        assert "actions/checkout" not in content, path
        for job in workflow["jobs"].values():
            assert len(job.get("steps", [])) == 1, path
            assert "run" in job["steps"][0], path
            assert "uses" not in job["steps"][0], path


def test_additional_source_template_and_ota_writers_are_quarantined():
    for path in (
        ".github/workflows/sync-uaa-vendor.yml",
        ".github/workflows/sync-template.yml",
        ".github/workflows/ota-self-update.yml",
        ".github/workflows/ota-reconcile.yml",
    ):
        workflow = load_workflow(path)
        assert workflow["jobs"], path
        assert all(job.get("if") is False for job in workflow["jobs"].values()), path
        assert all(value == "none" for value in workflow.get("permissions", {}).values()), path


def test_mirror_token_rotation_deploy_and_full_flush_writers_are_quarantined():
    for path in (
        ".github/workflows/mirror-orgs-full.yml",
        ".github/workflows/mirror-to-osp.yml",
        ".github/workflows/mirror-osp-to-gitlab.yml",
        ".github/workflows/mirror-osp-to-ooc.yml",
        ".github/workflows/mirror-chain-dispatch.yml",
        ".github/workflows/rotate-token.yml",
        ".github/workflows/critical-deploy-all.yml",
        ".github/workflows/full-chain-flush.yml",
    ):
        workflow = load_workflow(path)
        assert workflow.get("permissions", {}) == {}, path
        assert workflow["jobs"], path
        assert all(job.get("if") is False for job in workflow["jobs"].values()), path
        assert all(job.get("permissions", {}) == {} for job in workflow["jobs"].values()), path
        # Disabled jobs and empty token permissions are the execution boundary.



def test_additional_provider_writer_workflows_are_disabled_and_permissionless():
    for path in ADDITIONAL_WRITER_WORKFLOWS:
        workflow = load_workflow(path)
        assert workflow["jobs"], path
        assert all(job.get("if") is False for job in workflow["jobs"].values()), path
        assert all(value == "none" for value in workflow.get("permissions", {}).values()), path
        assert all(job.get("permissions", {}) == {} for job in workflow["jobs"].values()), path
