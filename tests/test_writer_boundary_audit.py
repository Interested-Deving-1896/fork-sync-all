"""Tests for the offline writer-boundary candidate scanner."""
import importlib.util
import json
from pathlib import Path

MODULE = Path(__file__).resolve().parents[1] / "scripts" / "writer-boundary-audit.py"
spec = importlib.util.spec_from_file_location("writer_boundary_audit", MODULE)
audit = importlib.util.module_from_spec(spec)
spec.loader.exec_module(audit)


def make_repo(tmp_path):
    (tmp_path / ".github/workflows").mkdir(parents=True)
    (tmp_path / "scripts").mkdir()
    (tmp_path / "fsa-api").mkdir()
    (tmp_path / "scripts" / "writer.sh").write_text(
        "# candidate only\n git push origin main\n gh workflow run deploy.yml\n",
        encoding="utf-8",
    )
    (tmp_path / ".github/workflows" / "writer.yml").write_text(
        "on:\n  workflow_dispatch:\nsteps:\n  - run: curl -X POST https://example.invalid/api\n",
        encoding="utf-8",
    )
    (tmp_path / "fsa-api" / "adapter.py").write_text(
        "requests.patch(url, json=payload)\n",
        encoding="utf-8",
    )
    return tmp_path


def test_finds_candidate_classes_without_exposing_source_lines(tmp_path):
    root = make_repo(tmp_path)
    report = audit.build_report(root, "a" * 40)
    classes = {item["candidate_class"] for item in report["candidates"]}
    assert "git_push_or_ref_write" in classes
    assert "github_workflow_dispatch" in classes
    assert "provider_http_mutation" in classes
    assert all(item["candidate_class"] != "workflow_event_or_dispatch" for item in report["candidates"])
    assert any(item["trigger"] == "workflow_dispatch" for item in report["trigger_hints"])
    assert all("content" not in item and "line_text" not in item for item in report["candidates"])
    assert report["source_revision"] == "a" * 40


def test_report_is_explicitly_incomplete_and_deterministic(tmp_path):
    root = make_repo(tmp_path)
    first = audit.build_report(root, "b" * 40)
    second = audit.build_report(root, "b" * 40)
    assert first == second
    assert first["inventory_complete"] is False
    assert first["coverage_status"] == "candidate_discovery_only"
    assert first["limitations"]
    assert first["candidate_class_counts"] == second["candidate_class_counts"]
    assert first["trigger_hint_count"] == len(first["trigger_hints"])


def test_missing_scan_roots_are_reported(tmp_path):
    (tmp_path / "scripts").mkdir()
    report = audit.build_report(tmp_path, "c" * 40)
    assert ".github/workflows" in report["missing_scan_roots"]
    assert "fsa-api" in report["missing_scan_roots"]


def test_cli_emits_valid_json(tmp_path, capsys, monkeypatch):
    root = make_repo(tmp_path)
    monkeypatch.setattr("sys.argv", ["writer-boundary-audit.py", "--root", str(root), "--revision", "d" * 40])
    assert audit.main() == 0
    output = capsys.readouterr().out
    parsed = json.loads(output)
    assert parsed["source_revision"] == "d" * 40
    assert parsed["inventory_complete"] is False
    assert parsed["coverage_status"] == "candidate_discovery_only"
