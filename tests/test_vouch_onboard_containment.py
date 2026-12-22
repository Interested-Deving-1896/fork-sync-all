from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = (ROOT / ".github" / "workflows" / "vouch-onboard.yml").read_text(encoding="utf-8")
ONBOARD = (ROOT / "scripts" / "vouch-onboard.sh").read_text(encoding="utf-8")
BUILDER = (ROOT / "scripts" / "vouch_entry_builder.py").read_text(encoding="utf-8")
VOUCH_MANAGE = (ROOT / ".github" / "workflows" / "vouch-manage.yml").read_text(encoding="utf-8")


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



def test_vouch_comment_workflow_keeps_pat_behind_associate_gate_and_writer_step():
    assert "contents: write" not in VOUCH_MANAGE
    assert "pull-requests: write" not in VOUCH_MANAGE
    assert "workflow_dispatch:" not in VOUCH_MANAGE
    assert "pull-requests: read" not in VOUCH_MANAGE
    check = VOUCH_MANAGE.split("- name: Check commenter permissions", 1)[1].split("- name: Parse command", 1)[0]
    assert "author_association == 'OWNER'" in check
    assert "author_association == 'MEMBER'" in check
    assert "author_association == 'COLLABORATOR'" in check
    assert "GH_TOKEN: ${{ secrets.SYNC_TOKEN }}" in check
    writer = VOUCH_MANAGE.split("- name: Open PR with change", 1)[1].split("- name: React to comment", 1)[0]
    assert "if: steps.apply.outputs.changed == 'true'" in writer
    assert "GH_TOKEN: ${{ secrets.SYNC_TOKEN }}" in writer
    reaction = VOUCH_MANAGE.split("- name: React to comment", 1)[1]
    assert "GH_TOKEN: ${{ github.token }}" in reaction
    assert "persist-credentials: false" in VOUCH_MANAGE
    assert "gh auth setup-git" in VOUCH_MANAGE

def test_vouch_comment_reason_is_single_line_bounded_data():
    assert 'reason = re.sub(r"[\\x00-\\x1f\\x7f]+", " ", m.group(3) or "")' in VOUCH_MANAGE
    assert 'reason = " ".join(reason.split())[:500]' in VOUCH_MANAGE
