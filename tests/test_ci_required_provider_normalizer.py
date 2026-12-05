import importlib.util
from pathlib import Path

MODULE = Path(__file__).resolve().parents[1] / "scripts" / "ci-required-provider-normalizer.py"
SPEC = importlib.util.spec_from_file_location("ci_required_provider_normalizer", MODULE)
NORMALIZER = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(NORMALIZER)


def test_github_normalizes_exact_sha_sources_and_policy():
    result = NORMALIZER.normalize_github(
        "owner/repo", "refs/heads/main", "abc123",
        {"check_runs": [{
            "id": 7, "name": "build", "head_sha": "abc123",
            "status": "completed", "conclusion": "success",
            "started_at": "2026-12-05T00:00:00Z",
        }]},
        [{"id": 8, "context": "lint", "sha": "old123", "state": "success"}],
        {"_retrieval_ok": True, "required_status_checks": {
            "contexts": ["lint"], "checks": [{"context": "build", "app_id": 4}],
        }},
        check_runs_complete=True, statuses_complete=True,
    )
    assert result["policy_available"] is True
    assert result["required_checks"] == ["build", "lint"]
    assert result["records"][0]["head_sha"] == "abc123"
    assert result["records"][1]["sha"] == "old123"
    assert result["records"][0]["provider_id"] == 7


def test_github_incomplete_capture_and_unavailable_policy_fail_closed():
    result = NORMALIZER.normalize_github(
        "owner/repo", "main", "abc123", {"check_runs": []}, [],
        {"_retrieval_ok": False},
        check_runs_complete=False, statuses_complete=True,
    )
    assert result["policy_available"] is False
    assert result["evidence_complete"] is False
    assert result["pagination_complete"] is False
    assert result["retrieval_errors"]


def test_github_duplicate_contexts_are_preserved_not_collapsed():
    run = {"name": "build", "head_sha": "abc123", "status": "completed", "conclusion": "success"}
    result = NORMALIZER.normalize_github(
        "owner/repo", "main", "abc123", {"check_runs": [run, run]}, [],
        {"_retrieval_ok": True, "required_status_checks": {"contexts": ["build"], "checks": []}},
        check_runs_complete=True, statuses_complete=True,
    )
    assert [item["name"] for item in result["records"]] == ["build", "build"]


def test_gitlab_keeps_pipeline_job_sha_and_never_guesses_policy():
    result = NORMALIZER.normalize_gitlab(
        "group/project", "main", "abc123",
        [{"id": 11, "sha": "abc123", "ref": "main", "status": "success"}],
        {"11": [{"id": 12, "name": "test", "status": "success"}]},
        [{"id": 13, "name": "lint", "sha": "old123", "status": "success"}],
        pipelines_complete=True, jobs_complete=True, statuses_complete=True,
    )
    assert result["policy_available"] is False
    assert result["required_checks"] == []
    assert result["records"][1]["sha"] == "abc123"
    assert result["records"][1]["pipeline_id"] == 11
    assert result["records"][2]["sha"] == "old123"


def test_gitlab_partial_pagination_is_incomplete():
    result = NORMALIZER.normalize_gitlab(
        "group/project", "main", "abc123", [], {}, [],
        pipelines_complete=True, jobs_complete=False, statuses_complete=True,
    )
    assert result["evidence_complete"] is False
    assert result["pagination_complete"] is False
    assert any("job" in error for error in result["retrieval_errors"])
