import importlib.util
from pathlib import Path
import pytest
from urllib.error import HTTPError
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("github_review_evidence", ROOT / "scripts" / "github_review_evidence.py")
assert SPEC and SPEC.loader
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)

HEAD = "b" * 40
BASE = "a" * 40

class FakeGitHub:
    def __init__(self, move_head=False, move_base=False, fail_path=None):
        self.calls = []
        self.pr_reads = 0
        self.move_head = move_head
        self.move_base = move_base
        self.fail_path = fail_path

    def get(self, url, token):
        self.calls.append(url)
        if token:
            assert "api.github.com" in url
        if self.fail_path and self.fail_path in url:
            raise MODULE.EvidenceCollectionError("github_api_read_failed")
        if "/pulls/7?" in url or url.endswith("/pulls/7"):
            self.pr_reads += 1
            head = ("c" * 40) if self.move_head and self.pr_reads > 1 else HEAD
            base = ("d" * 40) if self.move_base and self.pr_reads > 1 else BASE
            return ({"head": {"sha": head}, "base": {"sha": base},
                     "user": {"id": 1, "login": "author", "type": "User"}}, None)
        if url.endswith("/pulls/7/commits?per_page=100"):
            return ([{"author": {"id": 2, "login": "contributor", "type": "User"}}], None)
        if url.endswith("/pulls/7/reviews?per_page=100"):
            return ([{"id": 10, "user": {"id": 3, "login": "reviewer", "type": "User"},
                      "state": "APPROVED", "commit_id": HEAD, "submitted_at": "2026-12-21T00:00:00Z",
                      "html_url": "https://github.com/example/repo/pull/7#pullrequestreview-10"}], None)
        if url.endswith("/pulls/7/files?per_page=100"):
            return ([{"filename": "README.md"}], None)
        if "/check-runs?" in url:
            return ({"check_runs": [{"id": 22, "name": "tests", "status": "completed",
                    "conclusion": "success", "head_sha": HEAD, "html_url": "https://github.com/example/repo/actions/runs/22"}]}, None)
        raise AssertionError(url)


def test_collects_read_only_provider_evidence_and_does_not_claim_human_identity():
    fake = FakeGitHub()
    result = MODULE.collect_pull_request("example/repo", 7, token="secret", get_json=fake.get)
    assert result["head_sha"] == HEAD
    assert result["changed_files"] == ["README.md"]
    assert result["reviews"][0]["reviewer"]["login"] == "reviewer"
    assert result["reviews"][0]["state"] == "approved"
    assert result["reviews"][0]["dismissed"] is False
    assert result["reviews"][0]["reviewer"]["natural_person_verified"] is False
    assert result["natural_person_identity_verified"] is False
    assert result["required_checks_policy"] == "unknown"
    assert result["authorization_granted"] is False
    assert result["side_effects"] == "GET_only"
    assert len(fake.calls) == 6


def test_rejects_head_change_during_paginated_collection():
    fake = FakeGitHub(move_head=True)
    with pytest.raises(MODULE.EvidenceCollectionError, match="head_changed"):
        MODULE.collect_pull_request("example/repo", 7, get_json=fake.get)


def test_fails_closed_on_provider_api_failure():
    fake = FakeGitHub(fail_path="/reviews")
    with pytest.raises(MODULE.EvidenceCollectionError):
        MODULE.collect_pull_request("example/repo", 7, get_json=fake.get)


@pytest.mark.parametrize("repository,number", [("bad", 7), ("a/b/c", 7), ("example/repo", 0), ("example/repo", True)])
def test_rejects_invalid_request(repository, number):
    with pytest.raises(MODULE.EvidenceCollectionError):
        MODULE.collect_pull_request(repository, number, get_json=FakeGitHub().get)


def test_rejects_pagination_links_to_non_github_hosts():
    with pytest.raises(MODULE.EvidenceCollectionError, match="outside_github"):
        MODULE._safe_api_url("https://attacker.invalid/steal")


def test_paginates_check_runs_without_dropping_later_pages():
    fake = FakeGitHub()
    original = fake.get
    next_url = "https://api.github.com/repos/example/repo/commits/" + HEAD + "/check-runs?per_page=100&page=2"
    def paged(url, token):
        if "/check-runs?" in url and "page=2" not in url:
            payload, _ = original(url, token)
            return (payload, '<' + next_url + '>; rel="next"')
        if url == next_url:
            return ({"check_runs": [{"id": 23, "name": "security", "status": "completed",
                    "conclusion": "success", "head_sha": HEAD}]}, None)
        return original(url, token)
    result = MODULE.collect_pull_request("example/repo", 7, get_json=paged)
    assert {item["check_run_id"] for item in result["check_runs"]} == {22, 23}



def test_preserves_stale_review_and_stale_check_revisions_without_relabeling_them():
    fake = FakeGitHub()
    original = fake.get

    def stale_evidence(url, token):
        payload, link = original(url, token)
        if url.endswith("/pulls/7/reviews?per_page=100"):
            payload[0]["commit_id"] = "d" * 40
        if "/check-runs?" in url:
            payload["check_runs"][0]["head_sha"] = "e" * 40
        return payload, link

    result = MODULE.collect_pull_request("example/repo", 7, get_json=stale_evidence)
    assert result["reviews"][0]["commit_sha"] == "d" * 40
    assert result["check_runs"][0]["head_sha"] == "e" * 40
    assert result["head_sha"] == HEAD


def test_preserves_bot_reviewer_as_non_human_account_evidence():
    fake = FakeGitHub()
    original = fake.get

    def bot_review(url, token):
        payload, link = original(url, token)
        if url.endswith("/pulls/7/reviews?per_page=100"):
            payload[0]["user"] = {"id": 30, "login": "review-bot", "type": "Bot"}
        return payload, link

    result = MODULE.collect_pull_request("example/repo", 7, get_json=bot_review)
    actor = result["reviews"][0]["reviewer"]
    assert actor["account_type"] == "Bot"
    assert actor["account_identity_verified"] is True
    assert actor["natural_person_verified"] is False


def test_fails_closed_when_changed_file_manifest_contains_duplicates():
    fake = FakeGitHub()
    original = fake.get

    def duplicate_files(url, token):
        payload, link = original(url, token)
        if url.endswith("/pulls/7/files?per_page=100"):
            payload.append({"filename": "README.md"})
        return payload, link

    with pytest.raises(MODULE.EvidenceCollectionError, match="duplicates"):
        MODULE.collect_pull_request("example/repo", 7, get_json=duplicate_files)


def test_fails_closed_when_commit_contributor_identity_is_missing():
    fake = FakeGitHub()
    original = fake.get

    def missing_contributor(url, token):
        payload, link = original(url, token)
        if url.endswith("/pulls/7/commits?per_page=100"):
            payload[0]["author"] = None
        return payload, link

    with pytest.raises(MODULE.EvidenceCollectionError, match="contributor_identity"):
        MODULE.collect_pull_request("example/repo", 7, get_json=missing_contributor)


def test_fails_closed_when_collection_page_is_malformed():
    fake = FakeGitHub()
    original = fake.get

    def malformed_reviews(url, token):
        if url.endswith("/pulls/7/reviews?per_page=100"):
            return ({"unexpected": "object"}, None)
        return original(url, token)

    with pytest.raises(MODULE.EvidenceCollectionError, match="collection_response_invalid"):
        MODULE.collect_pull_request("example/repo", 7, get_json=malformed_reviews)



def test_rejects_pagination_loop_instead_of_returning_partial_evidence():
    url = "https://api.github.com/repos/example/repo/pulls/7/reviews?per_page=100"

    def looping(url_seen, token):
        return ([{"id": 1}], '<' + url + '>; rel="next"')

    with pytest.raises(MODULE.EvidenceCollectionError, match="pagination_loop"):
        MODULE._read_pages(url, None, looping)


def test_rejects_pagination_limit_instead_of_returning_partial_evidence():
    url = "https://api.github.com/repos/example/repo/pulls/7/reviews?per_page=100"

    def endless(url_seen, token):
        next_url = (
            url_seen.split("&page=")[0] + "&page=" + str(int(url_seen.rsplit("=", 1)[-1]) + 1)
            if "&page=" in url_seen
            else url_seen + "&page=2"
        )
        return ([{"id": 1}], '<' + next_url + '>; rel="next"')

    with pytest.raises(MODULE.EvidenceCollectionError, match="pagination_limit_exceeded"):
        MODULE._read_pages(url, None, endless)


def test_preserves_review_with_missing_actor_as_explicit_unknown_identity():
    fake = FakeGitHub()
    original = fake.get

    def missing_reviewer(url, token):
        payload, link = original(url, token)
        if url.endswith("/pulls/7/reviews?per_page=100"):
            payload[0]["user"] = None
        return payload, link

    result = MODULE.collect_pull_request("example/repo", 7, get_json=missing_reviewer)
    actor = result["reviews"][0]["reviewer"]
    assert actor["account_type"] == "unknown"
    assert actor["account_identity_verified"] is False
    assert actor["natural_person_verified"] is False


def test_rejects_malformed_check_run_page_without_partial_packet():
    fake = FakeGitHub()
    original = fake.get

    def malformed_checks(url, token):
        if "/check-runs?" in url:
            return ({"check_runs": "not-an-array"}, None)
        return original(url, token)

    with pytest.raises(MODULE.EvidenceCollectionError, match="check_runs_response_invalid"):
        MODULE.collect_pull_request("example/repo", 7, get_json=malformed_checks)


def test_rejects_base_change_during_paginated_collection():
    fake = FakeGitHub(move_base=True)
    with pytest.raises(MODULE.EvidenceCollectionError, match="base_changed"):
        MODULE.collect_pull_request("example/repo", 7, get_json=fake.get)


def test_refuses_redirects_without_forwarding_bearer_token():
    opener = Mock()
    opener.open.side_effect = HTTPError("https://api.github.com/repos/example/repo", 302, "Found", {}, None)
    with patch.object(MODULE.urllib.request, "build_opener", return_value=opener) as build:
        with pytest.raises(MODULE.EvidenceCollectionError, match="redirect_refused"):
            MODULE._default_get("https://api.github.com/repos/example/repo", "not-a-real-token")
    assert isinstance(build.call_args.args[0], MODULE._NoRedirect)
    opener.open.assert_called_once()
