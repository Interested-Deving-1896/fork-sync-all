"""Tests for the read-only KDE mirror parity audit."""
import importlib.util
from pathlib import Path

MODULE_PATH = Path(__file__).parents[1] / "scripts" / "audit-kde-mirror-parity.py"
SPEC = importlib.util.spec_from_file_location("audit_kde_mirror_parity", MODULE_PATH)
AUDIT = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(AUDIT)


def test_identical_refs_are_in_sync():
    result = AUDIT.compare_refs({"refs/heads/main": "abc", "refs/tags/v1": "def"},
                                {"refs/heads/main": "abc", "refs/tags/v1": "def"})
    assert result["status"] == "in_sync"
    assert result["differences"] == []


def test_missing_and_mismatched_refs_are_reported():
    result = AUDIT.compare_refs(
        {"refs/heads/main": "abc", "refs/heads/new": "123"},
        {"refs/heads/main": "def", "refs/tags/old": "456"},
    )
    assert result["status"] == "drift"
    assert {item["difference"] for item in result["differences"]} == {
        "sha_mismatch", "missing_from_mirror", "missing_from_upstream"
    }


def test_neon_upstream_uses_project_name():
    assert AUDIT.upstream_url("neon", {"name": "neon-settings"}) == (
        "https://invent.kde.org/neon/neon-settings.git"
    )


def test_groups_upstream_strips_only_expected_prefix():
    project = {
        "path_with_namespace":
            "openos-project/kde-ecosystem-deving/kde-groups/frameworks/kconfig"
    }
    assert AUDIT.upstream_url("groups", project) == (
        "https://invent.kde.org/frameworks/kconfig.git"
    )


def test_groups_rejects_out_of_scope_project():
    try:
        AUDIT.upstream_url("groups", {"path_with_namespace": "someone/else/repo"})
    except ValueError as exc:
        assert "outside expected" in str(exc)
    else:
        raise AssertionError("out-of-scope project was accepted")


def test_peeled_tag_refs_are_not_part_of_comparison(monkeypatch):
    class Result:
        stdout = (
            "abc\trefs/heads/main\n"
            "def\trefs/tags/v1\n"
            "def\trefs/tags/v1^{}\n"
        )
    monkeypatch.setattr(AUDIT.subprocess, "run", lambda *a, **k: Result())
    assert AUDIT.remote_refs("https://invent.kde.org/example/repo.git") == {
        "refs/heads/main": "abc", "refs/tags/v1": "def"
    }

def test_gitlab_group_project_enumeration_follows_pagination(monkeypatch):
    calls = []

    def fake_request(url):
        calls.append(url)
        if "page=1" in url:
            return [{"id": 1}], {"X-Next-Page": "2"}
        return [{"id": 2}], {"X-Next-Page": ""}

    monkeypatch.setattr(AUDIT, "request_json", fake_request)
    projects = AUDIT.fetch_group_projects("123", include_subgroups=True, include_archived=False)
    assert [project["id"] for project in projects] == [1, 2]
    assert len(calls) == 2
    assert "include_subgroups=true" in calls[0]
    assert "archived=false" in calls[0]
    assert "page=2" in calls[1]
