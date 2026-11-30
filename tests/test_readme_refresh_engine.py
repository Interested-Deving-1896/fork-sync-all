"""Offline tests for the read-only README refresh orchestrator."""
import importlib.util
from pathlib import Path

MODULE = Path(__file__).resolve().parents[1] / "scripts" / "readme_refresh_engine.py"
spec = importlib.util.spec_from_file_location("readme_refresh_engine", MODULE)
engine = importlib.util.module_from_spec(spec)
spec.loader.exec_module(engine)


def test_clear_report_is_scoped_and_read_only():
    report = engine.build_report(
        Path("."), ["README.md", "DOCS/architecture.md"], "abc123",
        [{"name": "readme-subsystem", "status": "passed", "exit_code": 0}],
    )
    assert report["status"] == "clear_within_scope"
    assert report["execution"] == {"network_accessed": False, "repository_content_mutated": False, "report_file_written": False, "provider_write": False}
    assert "Untracked/ignored files" in report["coverage"]["limitations"][1]


def test_missing_readme_is_reported():
    report = engine.build_report(Path("."), ["DOCS/architecture.md"], "abc123", [])
    assert report["status"] == "review_required"
    assert any(item["code"] == "REQUIRED_DOCUMENT_MISSING" for item in report["findings"])


def test_failed_validator_becomes_review_finding():
    report = engine.build_report(
        Path("."), ["README.md"], "abc123",
        [{"name": "lock-check", "status": "failed", "exit_code": 1, "detail": "stale lock"}],
    )
    assert any(item["code"] == "LOCAL_VALIDATOR_FAILED" for item in report["findings"])


def test_plan_is_review_only_and_does_not_claim_validation():
    report = engine.build_report(Path("."), ["README.md"], "abc123", [])
    assert all(item["action"] == "review_finding" for item in report["actions"])
    assert report["coverage"]["status"] == "complete_for_git_index_scope"
    assert "remote repository state" in report["coverage"]["limitations"][1]
