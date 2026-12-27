from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = (ROOT / ".github" / "workflows" / "vouch-onboard.yml").read_text(encoding="utf-8")


def test_privileged_vouch_onboarding_has_no_public_issue_trigger():
    assert "\\n  issues:" not in WORKFLOW
    assert "github.event.issue" not in WORKFLOW
    assert "Parse issue form" not in WORKFLOW
    assert "workflow_dispatch:" in WORKFLOW
    assert "schedule:" in WORKFLOW


def test_dispatch_inputs_are_passed_as_environment_data():
    assert 'INPUT_GITHUB_HANDLE: ${{ inputs.github_handle }}' in WORKFLOW
    assert 'REQUESTER_GITHUB: ${{ steps.mode.outputs.requester }}' in WORKFLOW
    assert 'run: bash scripts/vouch-onboard.sh' in WORKFLOW
