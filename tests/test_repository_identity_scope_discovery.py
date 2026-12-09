import importlib.util
import json
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
for name in ("repository_identity_resolver", "repository_identity_provider_discovery",
             "repository_identity_scope_discovery"):
    path = ROOT / "scripts" / f"{name}.py"
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
resolver = sys.modules["repository_identity_resolver"]
scope = sys.modules["repository_identity_scope_discovery"]


class ScopeDiscoveryTests(unittest.TestCase):
    @patch.object(scope, "_get")
    def test_github_user_pagination_and_normalization(self, get):
        repo = {"id": 17, "full_name": "alice/project", "html_url": "https://github.com/alice/project"}
        get.side_effect = [
            ({"type": "User"}, {}),
            ([repo], {}),
        ]
        result = scope.discover_scope("github", "alice", token="secret")
        self.assertEqual(result["status"], "complete")
        self.assertEqual(result["repositories_observed"], 1)
        self.assertEqual(result["records"][0]["identity"]["repository_id"], "17")
        self.assertNotIn("secret", json.dumps(result))
        self.assertIn("/users/alice/repos", get.call_args_list[1].args[0])

    @patch.object(scope, "_get")
    def test_github_organization_uses_org_endpoint_and_link_pagination(self, get):
        one = {"id": 21, "full_name": "acme/one", "html_url": "https://github.com/acme/one"}
        two = {"id": 22, "full_name": "acme/two", "html_url": "https://github.com/acme/two"}
        get.side_effect = [
            ({"type": "Organization"}, {}),
            ([one], {"link": '<https://api.github.com/orgs/acme/repos?type=all&page=2>; rel="next"'}),
            ([two], {}),
        ]
        result = scope.discover_scope("github", "acme")
        self.assertEqual(result["repositories_observed"], 2)
        self.assertIn("/orgs/acme/repos", get.call_args_list[1].args[0])

    @patch.object(scope, "_get")
    def test_gitlab_group_uses_x_next_page_and_subgroups(self, get):
        one = {"id": 31, "path_with_namespace": "team/one", "web_url": "https://gitlab.com/team/one"}
        two = {"id": 32, "path_with_namespace": "team/sub/two", "web_url": "https://gitlab.com/team/sub/two"}
        get.side_effect = [
            ([one], {"x-next-page": "2"}),
            ([two], {}),
        ]
        result = scope.discover_scope("gitlab", "team")
        self.assertEqual(result["repositories_observed"], 2)
        self.assertIn("include_subgroups=true", get.call_args_list[0].args[0])

    @patch.object(scope, "_get")
    def test_page_limit_is_reported_as_partial(self, get):
        repo = {"id": 41, "full_name": "alice/one", "html_url": "https://github.com/alice/one"}
        get.side_effect = [
            ({"type": "User"}, {}),
            ([repo], {"link": '<https://api.github.com/users/alice/repos?page=2>; rel="next"'}),
        ]
        result = scope.discover_scope("github", "alice", max_pages=1)
        self.assertEqual(result["status"], "partial")
        self.assertTrue(result["pagination_truncated"])

    def test_rejects_pagination_origin_escape(self):
        with self.assertRaises(scope.DiscoveryError):
            scope._same_api_origin("https://attacker.example/steal", "https://api.github.com", "github")

    def test_rejects_invalid_page_limit(self):
        with self.assertRaises(scope.DiscoveryError):
            scope.discover_scope("github", "alice", max_pages=0)


if __name__ == "__main__":
    unittest.main()
