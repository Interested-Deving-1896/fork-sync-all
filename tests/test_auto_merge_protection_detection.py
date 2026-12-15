"""Regression tests for the retired auto-merge protection helpers.

The production auto-merge entrypoint is intentionally disabled. These tests
exercise the historical, pure detection/deadline helpers from a test-only
fixture so their old fail-closed behavior remains documented without
reintroducing an active merge path.
"""

from pathlib import Path
import re
import subprocess


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "auto-merge-prs.sh"
FIXTURE = ROOT / "tests" / "fixtures" / "legacy_auto_merge_detection.sh"


def run_detector(responses: str, *, base: str = "main") -> str:
    source = FIXTURE.read_text(encoding="utf-8")
    match = re.search(
        r"(_detect_mechanism\(\) \{.*?\n\})\n\n_poll_deadline",
        source,
        flags=re.S,
    )
    assert match, "legacy mechanism detector fixture should remain extractable"
    harness = f"""
GH_API="https://api.github.com"
REPO="owner/repo"
BASE_FILTER="{base}"
MERGE_MECHANISM=""
{responses}
{match.group(1)}
_detect_mechanism
"""
    result = subprocess.run(
        ["bash", "-c", harness],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    return result.stdout.strip()


def test_active_default_branch_ruleset_selects_native_even_if_classic_api_forbidden():
    responses = r'''
gh_get() {
  case "$1" in
    */repos/owner/repo) printf '{"default_branch":"main"}' ;;
    */branches/main/protection) return 22 ;;
    */rulesets\?per_page=100) printf '[{"id":1,"target":"branch","enforcement":"active"}]' ;;
    */rulesets/1) printf '{"conditions":{"ref_name":{"include":["~DEFAULT_BRANCH"]}},"rules":[{"type":"required_status_checks","parameters":{"required_status_checks":[{"context":"CI Required"}]}}]}' ;;
    *) return 1 ;;
  esac
}
'''
    assert run_detector(responses) == "native"


def test_unknown_protection_fails_closed_when_rulesets_are_unavailable():
    responses = r'''
gh_get() {
  case "$1" in
    */repos/owner/repo) printf '{"default_branch":"main"}' ;;
    */branches/main/protection) return 22 ;;
    */rulesets\?per_page=100) return 22 ;;
    *) return 1 ;;
  esac
}
'''
    assert run_detector(responses) == "unsafe"


def test_confirmed_no_required_checks_keeps_poll_mode():
    responses = r'''
gh_get() {
  case "$1" in
    */repos/owner/repo) printf '{"default_branch":"main"}' ;;
    */branches/main/protection) printf '{"required_status_checks":null}' ;;
    */rulesets\?per_page=100) printf '[]' ;;
    *) return 1 ;;
  esac
}
'''
    assert run_detector(responses) == "poll"


def run_poll_deadline(now: int, per_pr_timeout_min: int, run_deadline: str = "") -> int:
    source = FIXTURE.read_text(encoding="utf-8")
    match = re.search(r"(_poll_deadline\(\) \{.*?\n\})", source, flags=re.S)
    assert match, "legacy poll deadline fixture should remain extractable"
    harness = f"""
{match.group(1)}
_poll_deadline "{now}" "{per_pr_timeout_min}" "{run_deadline}"
"""
    result = subprocess.run(["bash", "-c", harness], capture_output=True, text=True, check=False)
    assert result.returncode == 0, result.stderr
    return int(result.stdout.strip())


def test_poll_deadline_is_bounded_by_per_pr_timeout():
    assert run_poll_deadline(100, 5) == 400


def test_poll_deadline_never_exceeds_total_run_deadline():
    assert run_poll_deadline(100, 30, "250") == 250


def test_poll_deadline_uses_per_pr_deadline_when_run_budget_is_later():
    assert run_poll_deadline(100, 5, "500") == 400


def test_retired_workflow_is_disabled_instead_of_retaining_poll_settings():
    workflow = (ROOT / ".github" / "workflows" / "auto-merge-prs.yml").read_text(encoding="utf-8")
    assert "workflow_dispatch:" in workflow
    assert "workflow_run:" not in workflow
    assert "schedule:" not in workflow
    assert "pull-requests: read" in workflow
    assert 'POLL_TIMEOUT_MIN: "5"' not in workflow
    assert 'MAX_RUN_DURATION_MIN: "35"' not in workflow


def test_auto_merge_script_has_valid_bash_syntax() -> None:
    result = subprocess.run(
        ["bash", "-n", str(SCRIPT)],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr


def test_legacy_fixture_contains_only_pure_helpers():
    source = FIXTURE.read_text(encoding="utf-8")
    for forbidden in ("curl ", "gh api", "gh pr merge", "/pulls/"):
        assert forbidden not in source
