from __future__ import annotations
import importlib.util
import re
from pathlib import Path
import yaml

ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = (ROOT / ".github" / "workflows" / "vouch-onboard.yml").read_text(encoding="utf-8")
ONBOARD = (ROOT / "scripts" / "vouch-onboard.sh").read_text(encoding="utf-8")
REGISTRY = (ROOT / "scripts" / "vouch-registry.sh").read_text(encoding="utf-8")
SPEC = importlib.util.spec_from_file_location("vouch_entry_builder", ROOT / "scripts" / "vouch_entry_builder.py")
BUILDER = importlib.util.module_from_spec(SPEC)
assert SPEC and SPEC.loader
SPEC.loader.exec_module(BUILDER)

def test_privileged_onboarding_has_no_public_issue_trigger_or_body_interpolation():
    assert not re.search(r"^  issues:", WORKFLOW, re.M)
    assert "github.event.issue" not in WORKFLOW
    assert "workflow_dispatch:" in WORKFLOW and "schedule:" in WORKFLOW

def test_workflow_dispatch_values_are_passed_as_environment_data():
    assert "INPUT_MODE: ${{ inputs.mode }}" in WORKFLOW
    assert "REQUESTER_GITHUB: ${{ inputs.github_handle || '' }}" in WORKFLOW
    assert "run: bash scripts/vouch-onboard.sh" in WORKFLOW
    assert "GITLAB_HANDLES: ${{ inputs.gitlab_handles || '' }}" in WORKFLOW

def test_registry_fields_are_serialized_as_data_not_python_source():
    assert 'python3 "${SCRIPT_DIR}/vouch_entry_builder.py" "$@"' in ONBOARD
    assert "python3 - << PYEOF" not in ONBOARD

def test_quote_and_python_looking_values_remain_plain_registry_data():
    payload = "'; __import__('os').system('echo SHOULD_NOT_RUN'); #"
    values = ["contributor", "3", "individual", payload, "maintainer", payload,
              "github-user", payload, payload, "declaration", "none", "[]", payload]
    entry = BUILDER.build_entry(values)
    assert entry["role"] == payload and entry["url"] == payload
    assert entry["platforms"]["gitlab"] == payload
    assert entry["platforms"]["codeberg"] == payload and entry["notes"] == payload
    assert yaml.safe_load(yaml.safe_dump(entry)) == entry

def test_dispatch_workflows_must_be_json_array_of_strings():
    values = ["handle", "3", "individual", "Contributor", "maintainer", "", "", "", "",
              "declaration", "none", "__import__('os').system('echo unsafe')", ""]
    try:
        BUILDER.build_entry(values)
    except ValueError as exc:
        assert "JSON" in str(exc) or "dispatch_workflows" in str(exc)
    else:
        raise AssertionError("non-JSON workflow payload accepted")

def test_entry_rejects_invalid_tier_type_and_dispatch_scope():
    base = ["handle", "3", "individual", "Contributor", "maintainer", "", "", "", "",
            "declaration", "none", "[]", ""]
    for index, value in ((1, "0"), (2, "script"), (10, "writer")):
        candidate = list(base)
        candidate[index] = value
        try:
            BUILDER.build_entry(candidate)
        except ValueError:
            pass
        else:
            raise AssertionError(f"invalid value accepted at field {index}")

def test_registry_writer_is_fail_closed_and_pr_only():
    assert "authorize_registry_change" in WORKFLOW
    assert "github.actor == 'Interested-Deving-1896'" in WORKFLOW
    assert "inputs.authorize_registry_change == true" in WORKFLOW
    assert "VOUCH_REGISTRY_SCHEDULED_PROPOSALS" in WORKFLOW
    assert 'echo "dry_run=true" >> "$GITHUB_OUTPUT"' in WORKFLOW
    assert "contents: write" in WORKFLOW and "pull-requests: write" in WORKFLOW
    assert "gh pr create" in WORKFLOW and "--draft" in WORKFLOW
    assert 'git push origin "HEAD:refs/heads/${branch}"' in WORKFLOW
    assert "git push origin main" not in WORKFLOW
    assert "git push --force" not in WORKFLOW
    assert "git push origin" not in WORKFLOW.replace(
        'git push origin "HEAD:refs/heads/${branch}"', ""
    )

def test_registry_yaml_is_never_interpolated_into_python_source():
    assert 'printf \'%s\\n\' "$yaml_fragment" > "$entry_file"' in REGISTRY
    assert 'python3 - "${REGISTRY_FILE}" "$entry_file" <<\'PYEOF\'' in REGISTRY
    assert 'new_entry_yaml = """${yaml_fragment}"""' not in REGISTRY
