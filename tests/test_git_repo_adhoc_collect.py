"""Offline tests for FSA's explicit-scope provider inventory collector."""
import importlib.util
import json
from pathlib import Path
import unittest

MODULE_PATH = Path(__file__).resolve().parents[1] / "scripts" / "git_repo_adhoc_collect.py"
SPEC = importlib.util.spec_from_file_location("git_repo_adhoc_collect", MODULE_PATH)
collector = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(collector)


class ProviderCollectorTests(unittest.TestCase):
    def test_github_organization_follows_link_pagination(self):
        calls = []
        def transport(url, headers):
            calls.append(url)
            self.assertEqual(headers["Authorization"], "Bearer test-secret")
            page = len(calls)
            repo = {"id": page, "name": f"repo-{page}", "full_name": f"org/repo-{page}",
                    "html_url": f"https://github.com/org/repo-{page}", "default_branch": "main",
                    "owner": {"login": "org"}, "visibility": "private"}
            link = '<https://api.github.test/orgs/org/repos?page=2>; rel="next"' if page == 1 else ""
            return json.dumps([repo]).encode(), {"Link": link}
        result = collector.collect_inventory(
            provider="github", scope_kind="organization", scope="org", token="test-secret",
            api_base="https://api.github.test", transport=transport, observed_at="2026-12-04T00:00:00Z", allow_provider_reads=True)
        self.assertEqual(result["inventory_state"], "complete")
        self.assertEqual(len(result["repositories"]), 2)
        self.assertEqual(len(result["nodes"]), 2)
        self.assertEqual(result["edges"], [])
        self.assertEqual(len(calls), 2)

    def test_gitlab_group_uses_explicit_next_page_header(self):
        calls = []
        def transport(url, headers):
            calls.append(url)
            page = len(calls)
            repo = {"id": page, "name": f"repo-{page}", "path": f"repo-{page}",
                    "web_url": f"https://gitlab.test/group/repo-{page}", "default_branch": "main",
                    "namespace": {"full_path": "group"}, "visibility": "private"}
            return json.dumps([repo]).encode(), {"X-Next-Page": "2" if page == 1 else ""}
        result = collector.collect_inventory(
            provider="gitlab", scope_kind="group", scope="group", token="test-secret",
            api_base="https://gitlab.test/api/v4", transport=transport, allow_provider_reads=True)
        self.assertEqual(result["inventory_state"], "complete")
        self.assertEqual(len(result["repositories"]), 2)
        self.assertIn("include_subgroups=true", calls[0])
        self.assertIn("with_shared=false", calls[0])

    def test_http_failure_preserves_partial_data_and_marks_incomplete(self):
        calls = 0
        def transport(url, headers):
            nonlocal calls
            calls += 1
            if calls == 2:
                raise collector.CollectionFailure("provider_http_status_403")
            repo = {"id": 1, "name": "repo", "html_url": "https://github.com/org/repo",
                    "default_branch": "main", "owner": {"login": "org"}}
            return json.dumps([repo]).encode(), {"Link": '<https://api.github.test/orgs/org/repos?page=2>; rel="next"'}
        result = collector.collect_inventory(
            provider="github", scope_kind="organization", scope="org", token="secret",
            api_base="https://api.github.test", transport=transport, allow_provider_reads=True)
        self.assertEqual(result["inventory_state"], "incomplete")
        self.assertEqual(len(result["repositories"]), 1)
        self.assertIn("provider_http_status_403", result["evidence"])

    def test_malformed_page_and_missing_identity_fail_closed(self):
        bad_json = collector.collect_inventory(
            provider="github", scope_kind="user", scope="alice", token="secret",
            api_base="https://api.github.test",
            transport=lambda *_: (b"not-json", {}), allow_provider_reads=True)
        self.assertEqual(bad_json["inventory_state"], "incomplete")
        self.assertEqual(bad_json["repositories"], [])
        missing = collector.collect_inventory(
            provider="gitlab", scope_kind="user", scope="7", token="secret",
            api_base="https://gitlab.test/api/v4",
            transport=lambda *_: (json.dumps([{"id": 7, "name": "empty"}]).encode(), {}), allow_provider_reads=True)
        self.assertEqual(missing["inventory_state"], "incomplete")
        self.assertEqual(missing["repositories"], [])

    def test_cross_origin_pagination_link_is_rejected(self):
        result = collector.collect_inventory(
            provider="github", scope_kind="organization", scope="org", token="secret",
            api_base="https://api.github.test",
            transport=lambda *_: (b"[]", {"Link": '<https://evil.test/orgs/org/repos?page=2>; rel="next"'}), allow_provider_reads=True)
        self.assertEqual(result["inventory_state"], "incomplete")
        self.assertIn("pagination_link_origin_mismatch", result["evidence"])

    def test_repeated_cursor_and_page_limit_fail_closed(self):
        repeated = collector.collect_inventory(
            provider="github", scope_kind="organization", scope="org", token="secret",
            api_base="https://api.github.test",
            transport=lambda *_: (b"[]", {"Link": '<https://api.github.test/orgs/org/repos?type=all&per_page=100&page=1>; rel="next"'}),
            allow_provider_reads=True)
        self.assertEqual(repeated["inventory_state"], "incomplete")
        self.assertIn("pagination_cursor_repeated", repeated["evidence"])

        limited = collector.collect_inventory(
            provider="github", scope_kind="organization", scope="org", token="secret",
            api_base="https://api.github.test", max_pages=1,
            transport=lambda *_: (b"[]", {"Link": '<https://api.github.test/orgs/org/repos?type=all&per_page=100&page=2>; rel="next"'}),
            allow_provider_reads=True)
        self.assertEqual(limited["inventory_state"], "incomplete")
        self.assertIn("pagination_page_limit_reached", limited["evidence"])

    def test_scope_and_token_are_mandatory_and_provider_kind_is_explicit(self):
        with self.assertRaisesRegex(ValueError, "provider reads are disabled"):
            collector.collect_inventory(provider="github", scope_kind="organization", scope="org", token="secret")
        for kwargs in (
            {"provider": "github", "scope_kind": "organization", "scope": "", "token": "x", "allow_provider_reads": True},
            {"provider": "gitlab", "scope_kind": "group", "scope": "group", "token": "", "allow_provider_reads": True},
            {"provider": "github", "scope_kind": "group", "scope": "org", "token": "x", "allow_provider_reads": True},
        ):
            with self.subTest(kwargs=kwargs), self.assertRaises(ValueError):
                collector.collect_inventory(**kwargs)


    def test_same_origin_pagination_path_change_is_rejected(self):
        result = collector.collect_inventory(
            provider="github", scope_kind="organization", scope="org", token="secret",
            api_base="https://api.github.test",
            transport=lambda *_: (
                b"[]",
                {"Link": '<https://api.github.test/orgs/other/repos?page=2>; rel="next"'},
            ),
            allow_provider_reads=True,
        )
        self.assertEqual(result["inventory_state"], "incomplete")
        self.assertIn("pagination_link_path_mismatch", result["evidence"])

    def test_api_base_rejects_credentials_query_and_fragment(self):
        for api_base in (
            "https://user:password@api.github.test",
            "https://api.github.test?token=secret",
            "https://api.github.test#fragment",
        ):
            with self.subTest(api_base=api_base), self.assertRaises(ValueError):
                collector.collect_inventory(
                    provider="github", scope_kind="organization", scope="org",
                    token="secret", api_base=api_base, allow_provider_reads=True,
                )

    def test_duplicate_provider_repository_ids_make_inventory_incomplete(self):
        repo = {
            "id": 9, "name": "repo", "html_url": "https://github.com/org/repo",
            "default_branch": "main", "owner": {"login": "org"},
        }
        result = collector.collect_inventory(
            provider="github", scope_kind="organization", scope="org", token="secret",
            api_base="https://api.github.test",
            transport=lambda *_: (json.dumps([repo, repo]).encode(), {}),
            allow_provider_reads=True,
        )
        self.assertEqual(result["inventory_state"], "incomplete")
        self.assertEqual(len(result["repositories"]), 1)
        self.assertEqual(len(result["nodes"]), 1)
        self.assertEqual(result["repositories"][0]["observation"]["completeness"], "incomplete")
        self.assertIn("duplicate_provider_native_repository_id", result["evidence"])

    def test_late_malformed_record_marks_prior_profiles_incomplete(self):
        good = {
            "id": 1, "name": "good", "html_url": "https://github.com/org/good",
            "default_branch": "main", "owner": {"login": "org"},
        }
        bad = {"id": 2, "name": "missing-default-branch", "owner": {"login": "org"}}
        result = collector.collect_inventory(
            provider="github", scope_kind="organization", scope="org", token="secret",
            api_base="https://api.github.test",
            transport=lambda *_: (json.dumps([good, bad]).encode(), {}),
            allow_provider_reads=True,
        )
        self.assertEqual(result["inventory_state"], "incomplete")
        self.assertEqual(len(result["repositories"]), 1)
        self.assertEqual(result["repositories"][0]["observation"]["completeness"], "incomplete")
        self.assertEqual(result["nodes"][0]["observation"]["completeness"], "incomplete")


if __name__ == "__main__":
    unittest.main()
