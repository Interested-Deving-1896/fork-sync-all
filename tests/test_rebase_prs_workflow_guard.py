"""Regression tests for success-only workflow_run writer admission."""

from pathlib import Path
import re


ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = ROOT / ".github" / "workflows" / "rebase-prs.yml"


def test_rebase_writer_only_runs_after_successful_validate_config() -> None:
    text = WORKFLOW.read_text()

    assert re.search(
        r"(?m)^[ \\t]*workflow_run:[ \\t]*$",
        text,
    ), "rebase-prs must retain its workflow_run trigger"
    assert re.search(
        r"(?m)^[ \\t]*types:[ \\t]*\\[completed\\][ \\t]*$",
        text,
    ), "workflow_run completion events must remain explicit"
    assert re.search(
        r"(?m)^jobs:[ \\t]*\\n[ \\t]+rebase:[ \\t]*\\n"
        r"(?:(?:[ \\t]*#.*)?\\n)*[ \\t]+if:[ \\t]*"
        r"\\$\\{\\{[ \\t]*github\\.event_name[ \\t]*!=[ \\t]*'workflow_run'"
        r"[ \\t]*\\|\\|[ \\t]*github\\.event\\.workflow_run\\.conclusion"
        r"[ \\t]*==[ \\t]*'success'[ \\t]*\\}\\}",
        text,
    ), "write-capable rebase job must fail closed for non-success workflow_run events"


def test_rebase_writer_guard_does_not_disable_manual_or_scheduled_runs() -> None:
    text = WORKFLOW.read_text()

    assert re.search(r"(?m)^[ \\t]*schedule:[ \\t]*$", text)
    assert re.search(r"(?m)^[ \\t]*workflow_dispatch:[ \\t]*$", text)
    assert "github.event_name != 'workflow_run'" in text
