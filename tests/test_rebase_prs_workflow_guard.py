"""Regression tests for success-only workflow_run writer admission."""

from pathlib import Path
import re


ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = ROOT / ".github" / "workflows" / "rebase-prs.yml"


def test_rebase_writer_only_runs_after_successful_validate_config() -> None:
    text = WORKFLOW.read_text()

    assert re.search(
        r"(?m)^\s*workflow_run:\s*$",
        text,
    ), "rebase-prs must retain its workflow_run trigger"
    assert re.search(
        r"(?m)^\s*types:\s*\[completed\]\s*$",
        text,
    ), "workflow_run completion events must remain explicit"
    assert re.search(
        r"(?m)^jobs:\s*\n\s+rebase:\s*\n(?:[ \t]*#.*\n|[ \t]*\n)*\s+if:\s*"
        r"\$\{\{\s*github\.event_name\s*!=\s*'workflow_run'"
        r"\s*\|\|\s*github\.event\.workflow_run\.conclusion"
        r"\s*==\s*'success'\s*\}\}",
        text,
    ), "write-capable rebase job must fail closed for non-success workflow_run events"


def test_rebase_writer_guard_does_not_disable_manual_or_scheduled_runs() -> None:
    text = WORKFLOW.read_text()

    assert re.search(r"(?m)^\s*schedule:\s*$", text)
    assert re.search(r"(?m)^\s*workflow_dispatch:\s*$", text)
    assert "github.event_name != 'workflow_run'" in text
