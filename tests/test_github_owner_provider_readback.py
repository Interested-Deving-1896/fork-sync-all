import unittest
from unittest.mock import patch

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
        with self.assertRaises(ValueError):
            collector.collect("https://github.com/new-owner/project", "standalone")


if __name__ == "__main__":
    unittest.main()
