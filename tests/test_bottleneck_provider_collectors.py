from __future__ import annotations

import importlib.util
import json
from pathlib import Path
import sys

from jsonschema import Draft202012Validator, FormatChecker

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location(
    "bottleneck_provider_collectors",
    ROOT / "scripts" / "bottleneck_provider_collectors.py",
)
MODULE = importlib.util.module_from_spec(SPEC)
assert SPEC and SPEC.loader
sys.modules[SPEC.name] = MODULE
SPEC.loader.exec_module(MODULE)


class FakeClient:
    def __init__(self, responses):
        self.responses = responses
        self.urls = []

    def get(self, url):
        self.urls.append(url)
        if url not in self.responses:
            raise MODULE.CollectionError("unexpected request")
        return self.responses[url]


def test_github_pagination_follows_same_endpoint_and_checks_total():
    first = "https://api.github.test/repos/o/r/actions/runs?per_page=100"
    second = "https://api.github.test/repos/o/r/actions/runs?per_page=100&page=2"
    client = FakeClient({
        first: ({"total_count": 2, "workflow_runs": [{"id": 1}, {"id": 2}]},
                {"link": f'<{second}>; rel="next"'}),
        second: ({"total_count": 2, "workflow_runs": []}, {}),
    })
    result = MODULE.paginate(client, first, item_key="workflow_runs",
                             total_key="total_count")
    assert result["complete"] is True
    assert result["pages"] == 2
    assert result["expected_total"] == result["collected"] == 2
    assert client.urls == [first, second]


def test_gitlab_x_next_page_is_followed_sequentially():
    first = "https://gitlab.test/api/v4/projects/7/pipelines?per_page=100"
    second = first + "&page=2"
    client = FakeClient({
        first: ([{"id": 1}], {"x-next-page": "2"}),
        second: ([{"id": 2}], {}),
    })
    result = MODULE.paginate(client, first)
    assert result["complete"] is True
    assert [x["id"] for x in result["records"]] == [1, 2]


def test_pagination_rejects_cross_origin_link_and_marks_incomplete():
    first = "https://api.github.test/repos/o/r/actions/runs?per_page=100"
    client = FakeClient({
        first: ({"total_count": 1, "workflow_runs": [{"id": 1}]},
                {"link": '<https://attacker.test/steal>; rel="next"'}),
    })
    result = MODULE.paginate(client, first, item_key="workflow_runs",
                             total_key="total_count")
    assert result["complete"] is False
    assert "origin or endpoint" in result["gaps"][0]
    assert result["collected"] == 1


def test_github_collector_emits_allowlisted_provider_neutral_records():
    url = ("https://api.github.test/repos/o/r/actions/runs?"
           "per_page=100&created=%3E%3D2026-12-01+%3C%3D2026-12-02")
    client = FakeClient({
        url: ({
            "total_count": 1,
            "workflow_runs": [{
                "id": 12, "name": "CI", "status": "completed",
                "conclusion": "failure", "created_at": "2026-12-01T10:00:00Z",
                "run_started_at": "2026-12-01T10:01:00Z",
                "updated_at": "2026-12-01T10:02:00Z",
                "html_url": "https://github.test/o/r/actions/runs/12",
                "head_commit": {"message": "must not be retained"},
                "token": "must not be retained",
            }],
        }, {}),
    })
    report = MODULE.collect_github(
        "o/r", "2026-12-01T00:00:00Z", "2026-12-02T00:00:00Z",
        client=client, api_url="https://api.github.test",
    )
    assert report["status"] == "complete"
    assert report["read_only"] is True
    assert report["mutations_performed"] is False
    assert report["records"][0]["kind"] == "workflow_run"
    assert report["records"][0]["conclusion"] == "failure"
    assert "head_commit" not in report["records"][0]
    assert "token" not in report["records"][0]


def test_gitlab_collector_includes_pipeline_and_jobs_and_child_coverage():
    base = "https://gitlab.test/api/v4/projects/group%2Fproject"
    pipelines_url = (base + "/pipelines?per_page=100&updated_after="
                     "2026-12-01T00%3A00%3A00Z&updated_before="
                     "2026-12-02T00%3A00%3A00Z&order_by=updated_at&sort=asc")
    jobs_url = base + "/pipelines/22/jobs?per_page=100"
    client = FakeClient({
        pipelines_url: ([{
            "id": 22, "status": "failed", "ref": "main",
            "created_at": "2026-12-01T10:00:00Z",
            "started_at": "2026-12-01T10:01:00Z",
            "finished_at": "2026-12-01T10:03:00Z",
            "web_url": "https://gitlab.test/pipelines/22",
        }], {}),
        jobs_url: ([{
            "id": 99, "name": "test", "status": "failed",
            "created_at": "2026-12-01T10:00:00Z",
            "started_at": "2026-12-01T10:01:00Z",
            "finished_at": "2026-12-01T10:02:00Z",
            "web_url": "https://gitlab.test/jobs/99",
        }], {}),
    })
    report = MODULE.collect_gitlab(
        "group/project", "2026-12-01T00:00:00Z", "2026-12-02T00:00:00Z",
        client=client, api_url="https://gitlab.test/api/v4",
    )
    assert report["status"] == "complete"
    assert [r["kind"] for r in report["records"]] == ["pipeline", "job"]
    assert report["coverage"][0]["complete"] is True


def test_invalid_or_naive_time_windows_are_rejected():
    try:
        MODULE.collect_github("o/r", "2026-12-02T00:00:00Z",
                              "2026-12-01T00:00:00Z", client=FakeClient({}))
    except ValueError as exc:
        assert "start must not be after end" in str(exc)
    else:
        raise AssertionError("reversed window must fail")
    try:
        MODULE.collect_gitlab("group/project", "2026-12-01T00:00:00",
                              "2026-12-02T00:00:00Z", client=FakeClient({}))
    except ValueError as exc:
        assert "timezone" in str(exc)
    else:
        raise AssertionError("naive timestamp must fail")


def test_collection_envelope_validates_against_versioned_schema():
    schema_path = ROOT / "schema" / "bottleneck-collection.schema.json"
    schema = json.loads(schema_path.read_text(encoding="utf-8"))
    Draft202012Validator.check_schema(schema)
    report = MODULE._envelope(
        "github", "o/r", "2026-12-01T00:00:00Z", "2026-12-02T00:00:00Z",
        [], [{"endpoint": "actions/workflow-runs", "pages": 1,
              "expected_total": 0, "collected": 0, "complete": True, "gaps": []}],
    )
    Draft202012Validator(schema, format_checker=FormatChecker()).validate(report)
