import importlib.util
import unittest
from pathlib import Path

MODULE_PATH = Path(__file__).resolve().parents[1] / "scripts" / "repository_identity_resolver.py"
SPEC = importlib.util.spec_from_file_location("repository_identity_resolver", MODULE_PATH)
resolver = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(resolver)


def registry():
    return {
        "schema_version": "1.0.0",
        "repositories": [
            {"provider": "github", "host": "github.com",
             "identity": {"repository_id": 101}, "current_full_name": "owner/current",
             "role": "generation-backend", "aliases": ["owner/old"]},
            {"provider": "github", "host": "github.com",
             "identity": {"repository_id": 202}, "current_full_name": "owner/target",
             "role": "distribution-feed", "aliases": []},
        ],
    }


class RepositoryIdentityResolverTests(unittest.TestCase):
    def test_immutable_id_resolves(self):
        result = resolver.resolve(registry(), "github", "github.com", 101)
        self.assertEqual(result["status"], "resolved")
        self.assertEqual(result["matches"][0]["current_full_name"], "owner/current")

    def test_name_alone_never_resolves(self):
        result = resolver.resolve(registry(), "github", "github.com",
                                  current_full_name="owner/current")
        self.assertEqual(result["status"], "needs-review")
        self.assertIn("names-are-not-identity", result["reasons"])

    def test_provider_id_is_scoped_to_host_and_provider(self):
        result = resolver.resolve(registry(), "gitlab", "gitlab.com", 101)
        self.assertEqual(result["status"], "needs-review")

    def test_historical_alias_is_supporting_evidence_not_identity(self):
        result = resolver.resolve(registry(), "github", "github.com", 101, "owner/old")
        self.assertEqual(result["status"], "resolved")
        self.assertIn("historical-alias-confirmed", result["reasons"])

    def test_unrecognized_locator_requires_review(self):
        result = resolver.resolve(registry(), "github", "github.com", 101, "owner/renamed")
        self.assertEqual(result["status"], "needs-review")

    def test_rename_plan_is_dry_run(self):
        plan = resolver.plan_rename(registry(), "github", "github.com", 101, "owner/new")
        self.assertEqual(plan["status"], "planned")
        self.assertFalse(plan["writes_performed"])
        self.assertTrue(plan["requires_explicit_authorization"])

    def test_collision_blocks_rename(self):
        plan = resolver.plan_rename(registry(), "github", "github.com", 101, "owner/target")
        self.assertEqual(plan["status"], "blocked")
        self.assertIn("target-name-collision", plan["reasons"])

    def test_missing_immutable_id_blocks_plan(self):
        plan = resolver.plan_rename(registry(), "github", "github.com", None, "owner/new")
        self.assertEqual(plan["status"], "blocked")

    def test_duplicate_provider_ids_invalidate_registry(self):
        data = registry()
        data["repositories"].append(dict(data["repositories"][0]))
        self.assertEqual(resolver.validate_registry(data)[0].startswith("repositories[2]"), True)


if __name__ == "__main__":
    unittest.main()
