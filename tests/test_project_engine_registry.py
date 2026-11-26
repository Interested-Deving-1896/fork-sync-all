"""Contract and fail-closed policy tests for the project-engine registry."""

import json
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
REGISTRY = ROOT / "config" / "project-engines.json"
SCHEMA = ROOT / "schema" / "project-engines.schema.json"

EXPECTED = {
    "Interested-Deving-1896/OpenCiviWiki",
    "Interested-Deving-1896/wikitolearn-chapters-backend",
    "Interested-Deving-1896/wikitolearn-pages-backend",
    "Interested-Deving-1896/OpenSpace",
    "Interested-Deving-1896/contribute-foss",
    "Interested-Deving-1896/incus-gentoo-github-pullrequest-tester",
    "Interested-Deving-1896/wikitolearn-coursessecurity-backend",
    "Interested-Deving-1896/Panfrost.driver",
}


class ProjectEngineRegistryTests(unittest.TestCase):
    def setUp(self):
        self.registry = json.loads(REGISTRY.read_text(encoding="utf-8"))
        self.schema = json.loads(SCHEMA.read_text(encoding="utf-8"))


    def test_project_engine_registry_is_a_fleet_source(self):
        fleet = json.loads((ROOT / "config" / "fleet-engine.json").read_text(encoding="utf-8"))
        sources = {item["id"]: item for item in fleet["sources"]}
        self.assertIn("project-engines", sources)
        source = sources["project-engines"]
        self.assertEqual(source["path"], "config/project-engines.json")
        self.assertIn("project-domain-profile", source["authoritative_for"])
        self.assertIn("specialized-audit-capabilities", source["authoritative_for"])
        self.assertNotIn("write-authority", source["authoritative_for"])

    def test_registry_is_explicitly_audit_only(self):
        self.assertEqual(self.registry["mode"], "audit-only")
        self.assertEqual(self.registry["implementation_status"], "registry-contract")

    def test_all_eight_requested_projects_are_registered_once(self):
        projects = self.registry["projects"]
        repositories = [item["repository"] for item in projects]
        self.assertEqual(len(projects), 8)
        self.assertEqual(len(repositories), len(set(repositories)))
        self.assertEqual(set(repositories), EXPECTED)

    def test_every_project_has_a_dedicated_engine_and_unknowns(self):
        for project in self.registry["projects"]:
            with self.subTest(project=project["id"]):
                self.assertTrue(project["engine"])
                self.assertTrue(project["specialized_capabilities"])
                self.assertTrue(project["scope_evidence"])
                self.assertIsInstance(project["unknowns"], list)
                self.assertEqual(project["operation_authority"], "none")

    def test_registry_never_grants_implicit_mutation_authority(self):
        policy = self.registry["policy"]
        self.assertEqual(policy["default_operation_authority"], "none")
        self.assertEqual(policy["unknown_build_or_test_command"], "do-not-run")
        self.assertEqual(policy["secrets_access"], "deny")
        self.assertEqual(policy["release_and_deployment"], "deny")
        self.assertEqual(policy["destructive_operations"], "deny")
        self.assertIs(policy["registry_membership_grants_write"], False)
        self.assertIs(policy["require_evidence_before_capability_enablement"], True)

    def test_schema_is_versioned_and_fails_closed(self):
        self.assertEqual(self.schema["$schema"], "https://json-schema.org/draft/2020-12/schema")
        policy = self.schema["properties"]["policy"]["properties"]
        self.assertEqual(policy["default_operation_authority"]["const"], "none")
        self.assertEqual(policy["secrets_access"]["const"], "deny")
        self.assertEqual(policy["release_and_deployment"]["const"], "deny")


if __name__ == "__main__":
    unittest.main()
