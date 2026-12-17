"""Regression tests for fail-closed auto-merge protection detection."""

from pathlib import Path
import re
import subprocess
import unittest


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "auto-merge-prs.sh"


def run_detector(responses: str, *, base: str = "main") -> str:
    source = SCRIPT.read_text(encoding="utf-8")
    match = re.search(
        r"(_detect_mechanism\(\) \{.*?\n\})\n\nMECHANISM=",
        source,
        flags=re.S,
    )
    if not match:
        raise AssertionError("mechanism detector function should remain extractable")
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
    if result.returncode != 0:
        raise AssertionError(result.stderr)
    return result.stdout.strip()


def run_poll_deadline(now: int, per_pr_timeout_min: int, run_deadline: str = "") -> int:
    source = SCRIPT.read_text(encoding="utf-8")
    match = re.search(r"(_poll_deadline\(\) \{.*?\n\})", source, flags=re.S)
    if not match:
        raise AssertionError("poll deadline helper should remain extractable")
    harness = f"""
{match.group(1)}
_poll_deadline "{now}" "{per_pr_timeout_min}" "{run_deadline}"
"""
    result = subprocess.run(["bash", "-c", harness], capture_output=True, text=True, check=False)
    if result.returncode != 0:
        raise AssertionError(result.stderr)
    return int(result.stdout.strip())


class AutoMergeProtectionDetectionTests(unittest.TestCase):
    def test_active_default_branch_ruleset_selects_native_even_if_classic_api_forbidden(self):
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
        self.assertEqual(run_detector(responses), "native")

    def test_unknown_protection_fails_closed_when_rulesets_are_unavailable(self):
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
        self.assertEqual(run_detector(responses), "unsafe")

    def test_confirmed_no_required_checks_keeps_poll_mode(self):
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
        self.assertEqual(run_detector(responses), "poll")

    def test_poll_deadline_is_bounded_by_per_pr_timeout(self):
        self.assertEqual(run_poll_deadline(100, 5), 400)

    def test_poll_deadline_never_exceeds_total_run_deadline(self):
        self.assertEqual(run_poll_deadline(100, 30, "250"), 250)

    def test_poll_deadline_uses_per_pr_deadline_when_run_budget_is_later(self):
        self.assertEqual(run_poll_deadline(100, 5, "500"), 400)

    def test_auto_merge_workflow_is_disabled_until_policy_enforcement(self):
        workflow = (ROOT / ".github" / "workflows" / "auto-merge-prs.yml").read_text(encoding="utf-8")
        self.assertIn("workflow_dispatch:", workflow)
        self.assertNotIn("workflow_run:", workflow)
        self.assertNotIn("schedule:", workflow)
        self.assertIn("contents: read", workflow)
        self.assertNotIn("pull-requests: write", workflow)
        self.assertNotIn("scripts/auto-merge-prs.sh", workflow)

    def test_auto_merge_script_has_valid_bash_syntax(self):
        result = subprocess.run(
            ["bash", "-n", str(SCRIPT)],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(result.returncode, 0, result.stderr)


if __name__ == "__main__":
    unittest.main()
