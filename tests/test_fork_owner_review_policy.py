import importlib.util
from pathlib import Path
import unittest

MODULE = Path(__file__).resolve().parents[1] / "scripts" / "fork_owner_review_policy.py"
SPEC = importlib.util.spec_from_file_location("fork_owner_review_policy", MODULE)
ENGINE = importlib.util.module_from_spec(SPEC)
assert SPEC.loader is not None
SPEC.loader.exec_module(ENGINE)


def evidence():
    return {
        "schema_version": "1.0",
        "repository": {
            "platform": "github",
            "host": "github.com",
            "owner_type": "user",
            "owner_login": "new-owner",
            "owner_id": 101,
            "name": "project-fork",
            "repository_id": 9001,
            "relationship": "fork",
            "source_repository": "upstream/project",
            "source_repository_id": 8001,
            "source_owner_id": 202
        },
        "owner_principal": {
            "principal_type": "human",
            "login": "new-owner",
            "provider_user_id": 101,
            "role_basis": "creator",
            "scope": "personal_account_owner",
            "verified_repository_owner": True,
            "verification": {"provider": "github", "repository_id": 9001, "owner_id": 101},
            "accepted_policy": True,
            "accepted_at": "2026-12-23T00:00:00Z"
        },
        "author": {"login": "new-owner", "provider_user_id": 101},
        "other_gates": {
            "ci_clear": True,
            "security_clear": True,
            "policy_clear": True,
            "authorization_clear": True
        }
    }


class ForkOwnerReviewPolicyTests(unittest.TestCase):
    def test_verified_fork_owner_gets_author_exemption_only(self):
        result = ENGINE.evaluate(evidence())
        self.assertEqual(result["status"], "owner_exempt_review_not_required")
        self.assertTrue(result["independent_review_exempt"])
        self.assertFalse(result["review_required"])
        self.assertFalse(result["merge_permitted"])
        self.assertFalse(result["authorization_granted"])

    def test_other_contributor_still_requires_review(self):
        doc = evidence()
        doc["author"] = {"login": "contributor", "provider_user_id": 303}
        result = ENGINE.evaluate(doc)
        self.assertEqual(result["status"], "review_required")
        self.assertFalse(result["independent_review_exempt"])

    def test_upstream_owner_is_not_inherited(self):
        doc = evidence()
        doc["owner_principal"]["login"] = "upstream-owner"
        doc["owner_principal"]["provider_user_id"] = 202
        result = ENGINE.evaluate(doc)
        self.assertIn("owner_login_does_not_match_repository_owner", result["errors"])
        self.assertFalse(result["independent_review_exempt"])

    def test_repository_owner_must_be_verified(self):
        doc = evidence()
        doc["owner_principal"]["verified_repository_owner"] = False
        result = ENGINE.evaluate(doc)
        self.assertIn("repository_owner_not_verified", result["errors"])

    def test_owner_must_accept_policy(self):
        doc = evidence()
        doc["owner_principal"]["accepted_policy"] = False
        result = ENGINE.evaluate(doc)
        self.assertIn("owner_policy_acceptance_missing", result["errors"])

    def test_other_gates_are_not_bypassed(self):
        doc = evidence()
        doc["other_gates"]["security_clear"] = False
        result = ENGINE.evaluate(doc)
        self.assertEqual(result["status"], "owner_exempt_but_other_gates_blocked")
        self.assertTrue(result["independent_review_exempt"])
        self.assertFalse(result["other_gates_clear"])
        self.assertFalse(result["merge_permitted"])

    def test_organization_requires_delegated_human_maintainer(self):
        doc = evidence()
        doc["repository"]["owner_type"] = "organization"
        doc["repository"]["owner_login"] = "example-org"
        doc["repository"]["owner_id"] = 404
        doc["owner_principal"]["scope"] = "delegated_human_maintainer"
        result = ENGINE.evaluate(doc)
        self.assertIn("organization_owner_delegation_evidence_missing", result["errors"])

    def test_clone_requires_source_provenance(self):
        doc = evidence()
        doc["repository"]["relationship"] = "clone"
        doc["repository"].pop("source_repository_id")
        result = ENGINE.evaluate(doc)
        self.assertIn("source_repository_provenance_missing", result["errors"])

    def test_same_owner_fork_requires_explicit_attestation(self):
        doc = evidence()
        doc["repository"]["source_owner_id"] = 101
        result = ENGINE.evaluate(doc)
        self.assertIn("same_owner_source_relationship_unattested", result["errors"])


if __name__ == "__main__":
    unittest.main()
