from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = (ROOT / ".github" / "workflows" / "vouch-onboard.yml").read_text(encoding="utf-8")
ONBOARD = (ROOT / "scripts" / "vouch-onboard.sh").read_text(encoding="utf-8")
BUILDER = (ROOT / "scripts" / "vouch_entry_builder.py").read_text(encoding="utf-8")


def test_privileged_onboarding_has_no_public_issue_event_trigger_or_body_interpolation():
    assert "\n  issues:" not in WORKFLOW
    assert "github.event.issue.body" not in WORKFLOW
    assert "workflow_dispatch:" in WORKFLOW
    assert "schedule:" in WORKFLOW
    assert "INPUT_GITHUB_HANDLE" not in WORKFLOW
    assert 'REQUESTER_GITHUB: ${{ inputs.github_handle }}' in WORKFLOW


def test_registry_values_are_passed_to_serializer_as_arguments_not_python_source():
    assert 'python3 "${SCRIPT_DIR}/vouch_entry_builder.py" "$@"' in ONBOARD
    assert "python3 - << PYEOF" not in ONBOARD
    assert "yaml.safe_dump(entry" in BUILDER
