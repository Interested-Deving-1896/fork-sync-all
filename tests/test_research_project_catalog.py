import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CATALOG = json.loads((ROOT / "config/research-project-catalog.json").read_text())
EXPECTED = {
    "model-organisms-for-EM", "safety-framing-eval", "Memorisation-GPT2",
    "Retokenization-Probing", "measuring-performance-of-OR-models",
    "productivity_guard", "Neuroscope", "nocot-bench", "Crosscoders",
}

class ResearchProjectCatalogTests(unittest.TestCase):
    def test_schema_is_closed_and_declares_catalog_fields(self):
        schema = json.loads((ROOT / "schemas/research-project-catalog.schema.json").read_text())
        self.assertIs(schema["additionalProperties"], False)
        self.assertIn("projects", schema["properties"])
        self.assertIn("governance", schema["properties"])

    def test_exact_project_inventory(self):
        actual = {item["repository"].split("/", 1)[1] for item in CATALOG["projects"]}
        self.assertEqual(actual, EXPECTED)

    def test_unique_ids_and_repository_names(self):
        projects = CATALOG["projects"]
        self.assertEqual(len({p["id"] for p in projects}), len(projects))
        self.assertEqual(len({p["repository"] for p in projects}), len(projects))

    def test_every_project_belongs_to_one_declared_family(self):
        families = {family["id"]: set(family["projects"]) for family in CATALOG["project_families"]}
        members = [project for values in families.values() for project in values]
        self.assertEqual(len(members), len(set(members)))
        self.assertEqual(set(members), EXPECTED)
        for project in CATALOG["projects"]:
            self.assertIn(project["repository"].split("/", 1)[1], families[project["family"]])

    def test_fail_closed_governance(self):
        governance = CATALOG["governance"]
        self.assertEqual(governance["default_execution"], "disabled")
        self.assertTrue(governance["independent_review_required"])
        for key in ("automatic_import", "automatic_execution", "automatic_model_api_calls",
                    "automatic_dataset_access", "automatic_artifact_download", "automatic_publication"):
            self.assertIs(governance[key], False)
        self.assertEqual(governance["registry_authority"], "#1168")
        self.assertEqual(governance["workflow_binding_authority"], "#1175")
        self.assertEqual(governance["authorization_authority"], "#1011")

    def test_all_projects_remain_pending_review(self):
        self.assertTrue(all(p["intake_status"] == "review_required" for p in CATALOG["projects"]))

    def test_sensitive_projects_have_explicit_controls(self):
        projects = {p["id"]: p for p in CATALOG["projects"]}
        self.assertTrue(any("Screen capture" in c for c in projects["productivity-guard"]["special_controls"]))
        self.assertTrue(any("sealed" in c.lower() for c in projects["nocot-bench"]["special_controls"]))
        self.assertTrue(any("model api" in c.lower() for c in projects["safety-framing-eval"]["special_controls"]))

if __name__ == "__main__":
    unittest.main()
