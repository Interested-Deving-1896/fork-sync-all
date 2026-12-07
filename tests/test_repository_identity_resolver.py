import importlib.util
import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MODULE_PATH = ROOT / "scripts" / "repository_identity_resolver.py"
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
        self.assertTrue(resolver.validate_registry(data)[0].startswith("repositories[2]"))

    def test_penguins_eggs_registry_contains_verified_distinct_roles(self):
        path = ROOT / "config" / "penguins-eggs-repository-identity.json"
        data = json.loads(path.read_text(encoding="utf-8"))
        self.assertEqual(resolver.validate_registry(data), [])
        self.assertEqual(len(data["repositories"]), 8)
        by_name = {r["current_full_name"].split("/")[-1]: r for r in data["repositories"]}
        self.assertEqual(by_name["oa-tools"]["generation"], "next")
        self.assertEqual(by_name["penguins-eggs"]["generation"], "legacy")
        self.assertEqual(by_name["penguins-eggs"]["intended_future_full_name"],
                         "Interested-Deving-1896/penguins-eggs-legacy")
        self.assertEqual(by_name["penguins-eggs-repo"]["role"], "distribution-feed")
        self.assertEqual(by_name["penguins-eggs-ppa"]["role"], "distribution-feed")
        self.assertNotEqual(by_name["oa-tools"]["identity"]["repository_id"],
                            by_name["penguins-eggs"]["identity"]["repository_id"])


    def test_github_provider_record_normalizes_immutable_identity(self):
        result = resolver.normalize_provider_record("GitHub", "GitHub.com", {
            "id": 101, "node_id": "R_kgDExample", "full_name": "owner/renamed",
            "html_url": "https://github.com/owner/renamed",
            "clone_url": "https://github.com/owner/renamed.git", "default_branch": "main",
        })
        self.assertEqual(result["provider"], "github")
        self.assertEqual(result["host"], "github.com")
        self.assertEqual(result["identity"]["repository_id"], "101")
        self.assertEqual(result["current_full_name"], "owner/renamed")

    def test_gitlab_provider_record_normalizes_path_with_namespace(self):
        result = resolver.normalize_provider_record("gitlab", "gitlab.com", {
            "id": 303, "path_with_namespace": "group/subgroup/project",
            "web_url": "https://gitlab.com/group/subgroup/project",
            "http_url_to_repo": "https://gitlab.com/group/subgroup/project.git",
            "default_branch": "main",
        })
        self.assertEqual(result["identity"]["repository_id"], "303")
        self.assertEqual(result["current_full_name"], "group/subgroup/project")

    def test_provider_normalizer_strips_url_credentials_and_query(self):
        result = resolver.normalize_provider_record("gitlab", "gitlab.com", {
            "id": 303, "path_with_namespace": "group/project",
            "web_url": "https://user:secret@gitlab.com/group/project?token=secret#fragment",
            "http_url_to_repo": "https://oauth2:secret@gitlab.com/group/project.git?private_token=secret",
        })
        self.assertEqual(result["canonical_url"], "https://gitlab.com/group/project")
        self.assertEqual(result["clone_url"], "https://gitlab.com/group/project.git")
        self.assertNotIn("secret", json.dumps(result))

    def test_provider_normalizer_rejects_missing_immutable_id(self):
        with self.assertRaises(ValueError):
            resolver.normalize_provider_record("github", "github.com", {"full_name": "owner/repo"})

    def test_lineage_audit_reports_dangling_and_self_references(self):
        data = registry()
        data["repositories"][0]["lineage"] = [
            {"relation": "mirrors", "target": "owner/missing"},
            {"relation": "forked-from", "target": "owner/current"},
        ]
        result = resolver.audit_lineage(data)
        codes = {finding["code"] for finding in result["findings"]}
        self.assertIn("unresolved-lineage-target", codes)
        self.assertIn("self-referential-lineage", codes)
        self.assertFalse(result["writes_performed"])

    def test_lineage_audit_detects_cycles(self):
        data = registry()
        data["repositories"][0]["lineage"] = [{"relation": "mirrors", "target": "owner/target"}]
        data["repositories"][1]["lineage"] = [{"relation": "mirrors", "target": "owner/current"}]
        result = resolver.audit_lineage(data)
        self.assertIn("lineage-cycle", {finding["code"] for finding in result["findings"]})

    def test_lineage_audit_accepts_clean_registry(self):
        result = resolver.audit_lineage(registry())
        self.assertEqual(result["status"], "clean")
        self.assertEqual(result["findings"], [])

    def test_post_rename_verification_requires_id_and_expected_name(self):
        observed = {"id": 101, "full_name": "owner/new"}
        result = resolver.verify_rename_observation("github", "github.com", 101, "owner/new", observed)
        self.assertEqual(result["status"], "verified")
        mismatch = resolver.verify_rename_observation("github", "github.com", 999, "owner/new", observed)
        self.assertEqual(mismatch["status"], "unverified")
        self.assertIn("immutable-repository-id-mismatch", mismatch["reasons"])


if __name__ == "__main__":
    unittest.main()
