import unittest
from urllib.error import HTTPError
from unittest.mock import Mock, patch

from scripts import github_owner_provider_readback as collector


def repo(name="new-owner/project", repo_id=9001, owner_id=101, owner_type="User",
         fork=False, parent=None):
    return {
        "id": repo_id, "name": name.split("/")[-1], "full_name": name,
        "fork": fork, "owner": {"id": owner_id, "login": name.split("/")[0],
        "type": owner_type}, "parent": parent,
    }


class ProviderReadbackTests(unittest.TestCase):
    def test_personal_repository_readback_is_read_only_and_not_consent(self):
        with patch.object(collector, "github_get", return_value=repo()):
            result = collector.collect("new-owner/project", "standalone")
        self.assertTrue(result["read_only"])
        self.assertEqual(result["repository"]["repository_id"], 9001)
        self.assertIn("does_not_prove_owner_policy_acceptance", result["limitations"])
        self.assertFalse(result["source_relationship_verified"])

    def test_organization_owner_type_is_preserved(self):
        with patch.object(collector, "github_get",
                          return_value=repo(owner_type="Organization")):
            result = collector.collect("new-owner/project", "standalone")
        self.assertEqual(result["repository"]["owner_type"], "organization")

    def test_fork_parent_must_match_requested_source(self):
        target = repo(fork=True, parent={"id": 8001, "full_name": "upstream/project"})
        source = repo("upstream/project", repo_id=8001, owner_id=202)
        with patch.object(collector, "github_get", side_effect=[target, source]):
            result = collector.collect("new-owner/project", "fork", "upstream/project")
        self.assertTrue(result["source_relationship_verified"])
        self.assertEqual(result["source"]["repository_id"], 8001)

    def test_fork_with_mismatched_parent_fails_closed(self):
        target = repo(fork=True, parent={"id": 7000, "full_name": "other/project"})
        source = repo("upstream/project", repo_id=8001, owner_id=202)
        with patch.object(collector, "github_get", side_effect=[target, source]):
            with self.assertRaises(collector.ProviderError):
                collector.collect("new-owner/project", "fork", "upstream/project")

    def test_clone_source_readback_does_not_claim_relationship_proof(self):
        target = repo()
        source = repo("upstream/project", repo_id=8001, owner_id=202)
        with patch.object(collector, "github_get", side_effect=[target, source]):
            result = collector.collect("new-owner/project", "clone", "upstream/project")
        self.assertFalse(result["source_relationship_verified"])
        self.assertIn("does_not_prove_clone_derivation", result["limitations"])

    def test_fork_and_clone_require_source_locator(self):
        with self.assertRaises(ValueError):
            collector.collect("new-owner/project", "fork")
        with self.assertRaises(ValueError):
            collector.collect("new-owner/project", "clone")

    def test_invalid_repository_locator_rejected(self):
        for locator in (
            "https://github.com/new-owner/project",
            "../project",
            "owner/..",
            "./project",
            "owner/.",
        ):
            with self.subTest(locator=locator):
                with self.assertRaises(ValueError):
                    collector.collect(locator, "standalone")

    def test_source_locator_is_validated_before_any_provider_read(self):
        with patch.object(collector, "github_get") as get:
            with self.assertRaises(ValueError):
                collector.collect("new-owner/project", "clone", "../upstream")
        get.assert_not_called()

    def test_redirect_is_refused_without_following_it(self):
        opener = Mock()
        opener.open.side_effect = HTTPError(
            "https://api.github.com/repos/new-owner/project", 302, "Found", {}, None
        )
        with patch.object(collector, "build_opener", return_value=opener) as build:
            with self.assertRaisesRegex(collector.ProviderError, "redirect refused"):
                collector.github_get("new-owner/project", token="not-a-real-token")
        self.assertEqual(len(build.call_args.args), 1)
        self.assertIsInstance(build.call_args.args[0], collector._NoRedirect)
        opener.open.assert_called_once()


if __name__ == "__main__":
    unittest.main()
