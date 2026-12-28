from pathlib import Path
import shutil
import subprocess


ROOT = Path(__file__).resolve().parents[1]


def test_workflow_trigger_injection_is_idempotent(tmp_path: Path) -> None:
    docs_dir = tmp_path / "docs"
    docs_dir.mkdir()
    trigger_file = docs_dir / "workflow-triggers.md"
    shutil.copy(ROOT / "docs/workflow-triggers.md", trigger_file)

    command = (
        "import runpy; "
        f"module = runpy.run_path({str(ROOT / 'scripts/generate-book-pages.py')!r}, "
        "run_name='generate_book_pages_test'); "
        f"module['inject_triggers_index']({str(trigger_file)!r}, 'test')"
    )
    subprocess.run(["python3", "-c", command], check=True)
    first = trigger_file.read_text()
    subprocess.run(["python3", "-c", command], check=True)
    second = trigger_file.read_text()

    assert first == second
    assert "\n\n\n" not in second


def test_workflow_prefixed_name_is_counted_in_section_index(tmp_path: Path) -> None:
    trigger_file = tmp_path / "workflow-triggers.md"
    trigger_file.write_text(
        "# Workflow Triggers\\n\\n"
        "---\\n\\n"
        "## Full Pipeline\\n\\n"
        "| Workflow | Synopsis | File | Schedule | Also triggers on |\\n"
        "|---|---|---|---|---|\\n"
        "| Workflow Completion Router | Routes completion events | workflow-completion-router.yml | — | dispatch |\\n"
        "| Flush Lifecycle Manager | Coordinates flush stages | flush-lifecycle.yml | — | dispatch |\\n"
        "\\n## Schedule Summary (UTC)\\n"
    )

    command = (
        "import runpy; "
        f"module = runpy.run_path({str(ROOT / 'scripts/generate-book-pages.py')!r}, "
        "run_name='generate_book_pages_test'); "
        f"module['inject_triggers_index']({str(trigger_file)!r}, 'test')"
    )
    subprocess.run(["python3", "-c", command], check=True)
    rendered = trigger_file.read_text()

    assert "| [Full Pipeline](#full-pipeline) | 2 |" in rendered
