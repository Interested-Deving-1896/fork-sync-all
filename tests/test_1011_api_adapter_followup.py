"""Regression tests for the remaining FSA API adapter writer paths."""

from pathlib import Path
import re
import subprocess

ROOT = Path(__file__).resolve().parents[1]


def test_repository_onboarding_is_plan_only_by_default_and_denies_live_dispatch():
    source = (ROOT / "fsa-api/core/adapters/repos/onboard.sh").read_text()
    assert 'DRY_RUN="${BODY_dry_run:-true}"' in source
    assert "live repository onboarding denied" in source
    assert re.search(r'if \[\[ "\$DRY_RUN" != "true" \]\]; then.*?exit 1\nfi', source, re.S)
    assert "fsa_api POST" not in source


def test_notification_triage_is_plan_only_and_never_calls_mutating_script_mode():
    source = (ROOT / "fsa-api/core/adapters/notifications/triage.sh").read_text()
    assert 'DRY_RUN="${BODY_dry_run:-true}"' in source
    assert "live notification triage denied" in source
    assert "--list --json" in source
    assert 'bash "$NOTIF_SCRIPT" --auto-triage' not in source


def test_both_adapters_validate_boolean_and_fail_closed():
    for path in (
        "fsa-api/core/adapters/repos/onboard.sh",
        "fsa-api/core/adapters/notifications/triage.sh",
    ):
        source = (ROOT / path).read_text()
        assert 'if [[ "$DRY_RUN" != "true" && "$DRY_RUN" != "false" ]]' in source
        assert 'if [[ "$DRY_RUN" != "true" ]]; then' in source


def test_modified_adapters_pass_bash_syntax_check():
    for path in (
        "fsa-api/core/adapters/repos/onboard.sh",
        "fsa-api/core/adapters/notifications/triage.sh",
    ):
        subprocess.run(["bash", "-n", str(ROOT / path)], check=True)
