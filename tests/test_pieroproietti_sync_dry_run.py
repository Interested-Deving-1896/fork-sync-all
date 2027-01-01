"""Regression tests for the Pieroproietti GitLab mirror dry-run write barrier."""

from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "sync-pieroproietti-gl-forks.sh"
WORKFLOW = ROOT / ".github" / "workflows" / "sync-pieroproietti-gl-forks.yml"


def test_workflow_defaults_scheduled_and_manual_runs_to_dry_run():
    text = WORKFLOW.read_text(encoding="utf-8")
    assert (
        "DRY_RUN: ${{ github.event_name != 'workflow_dispatch' || "
        "inputs.dry_run == true || github.event.inputs.dry_run == 'true' }}"
    ) in text


def test_script_validates_dry_run_and_blocks_git_push_calls():
    text = SCRIPT.read_text(encoding="utf-8")
    assert 'DRY_RUN_RAW="${DRY_RUN:-false}"' in text
    assert "DRY_RUN must be true/false" in text
    assert 'if [[ "$DRY_RUN" == "true" ]]; then' in text
    assert 'DRY_RUN: would push tags' in text
    assert 'DRY_RUN: would force-update branch' in text
    assert 'git push "$gl_auth_url" --tags' in text
    assert 'git push "$gl_auth_url" "+${ref}:${ref}"' in text


def test_release_creation_is_suppressed_in_dry_run_and_receives_context():
    text = SCRIPT.read_text(encoding="utf-8")
    assert 'DRY_RUN="$DRY_RUN" GL_API="$GL_API" GL_PID="$gl_pid"' in text
    assert 'dry_run = os.environ.get("DRY_RUN", "false").lower() == "true"' in text
    assert 'if dry_run:' in text
    assert 'DRY_RUN: would create GitLab release' in text
    assert 'method="POST"' in text
