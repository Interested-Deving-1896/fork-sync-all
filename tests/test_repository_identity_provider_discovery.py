import importlib.util
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
resolver_spec = importlib.util.spec_from_file_location(
    "repository_identity_resolver", ROOT / "scripts" / "repository_identity_resolver.py"
)
resolver = importlib.util.module_from_spec(resolver_spec)
sys.modules[resolver_spec.name] = resolver
resolver_spec.loader.exec_module(resolver)

discovery_spec = importlib.util.spec_from_file_location(
    "repository_identity_provider_discovery",
    ROOT / "scripts" / "repository_identity_provider_discovery.py",
)
discovery = importlib.util.module_from_spec(discovery_spec)
sys.modules[discovery_spec.name] = discovery
discovery_spec.loader.exec_module(discovery)


class ProviderDiscoveryTests(unittest.TestCase):
    @patch.object(discovery, "_request_json")
    def test_github_discovery_normalizes_provider_observation(self, request):
        request.return_value = ({
            "id": 123, "node_id": "R_kgDOExample",
            "full_name": "owner/project", "html_url": "https://github.com/owner/project",
        }, {})
        result = discovery.discover_repository("github", "owner/project", token="not-output")
        self.assertEqual(result["identity"]["repository_id"], "123")
        self.assertEqual(result["current_full_name"], "owner/project")
        self.assertEqual(request.call_args.args[0], "https://api.github.com/repos/owner/project")
        self.assertNotIn("not-output", str(result))

    @patch.object(discovery, "_request_json")
    def test_gitlab_nested_namespace_is_url_encoded(self, request):
        request.return_value = ({
            "id": 456, "path_with_namespace": "group/sub/project",
            "web_url": "https://gitlab.com/group/sub/project",
        }, {})
        result = discovery.discover_repository("gitlab", "group/sub/project")
        self.assertEqual(result["identity"]["repository_id"], "456")
        self.assertEqual(request.call_args.args[0],
                         "https://gitlab.com/api/v4/projects/group%2Fsub%2Fproject")

    def test_rejects_non_https_api_root_and_embedded_credentials(self):
        for root in ("http://gitlab.example/api/v4",
                     "https://user:secret@gitlab.example/api/v4"):
            with self.subTest(root=root):
                with self.assertRaises(discovery.DiscoveryError):
                    discovery.discover_repository("gitlab", "group/project", api_root=root)

    def test_rejects_unqualified_github_locator(self):
        with self.assertRaises(discovery.DiscoveryError):
            discovery.discover_repository("github", "project")

    @patch.object(discovery, "urlopen", side_effect=Exception("must not leak"))
    def test_unknown_provider_fails_before_network(self, request):
        with self.assertRaises(discovery.DiscoveryError):
            discovery.discover_repository("bitbucket", "owner/project")
        request.assert_not_called()


if __name__ == "__main__":
    unittest.main()
