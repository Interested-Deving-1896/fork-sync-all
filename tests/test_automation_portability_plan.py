import importlib.util
import json
import tempfile
import unittest
from pathlib import Path

MODULE_PATH = Path(__file__).resolve().parents[1] / "scripts" / "automation-portability-plan.py"
SPEC = importlib.util.spec_from_file_location("automation_portability_plan", MODULE_PATH)
MODULE = importlib.util.module_from_spec(SPEC)
assert SPEC and SPEC.loader
SPEC.loader.exec_module(MODULE)


class PortabilityPlanTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.source = self.root / ".github" / "workflows" / "build.yml"
        self.source.parent.mkdir(parents=True)
        self.source.write_text("name: Build\njobs: {}\n", encoding="utf-8")

    def tearDown(self):
        self.temp.cleanup()

    def test_same_provider_plan_is_byte_preserving_and_read_only(self):
        plan = MODULE.assess(
            self.root, Path(".github/workflows/build.yml"),
            "github_actions", "github_actions", "pipeline",
        )
        self.assertEqual(plan["compatibility"]["status"], "lossless")
        self.assertEqual(plan["conversion"], "byte-preserving-native-export")
        self.assertFalse(plan["writes_performed"])
        self.assertFalse(plan["automation_executed"])
        self.assertTrue(plan["dry_run"])
        self.assertTrue(plan["requires_authorization"])

    def test_cross_provider_pipeline_is_blocked_without_semantic_proof(self):
        self.source.write_text("""name: Deploy
on: [push]
permissions:
  contents: read
concurrency:
  group: deploy
jobs:
  deploy:
    runs-on: ubuntu-latest
    environment: production
    strategy:
      matrix:
        python: ['3.12', '3.13']
    steps:
      - uses: actions/upload-artifact@v4
""", encoding="utf-8")
        plan = MODULE.assess(
            self.root, Path(".github/workflows/build.yml"),
            "github_actions", "gitlab_ci", "pipeline",
        )
        self.assertEqual(plan["compatibility"]["status"], "blocked")
        self.assertEqual(plan["conversion"], "not-performed")
        self.assertIn("permissions", plan["compatibility"]["detected_features"])
        self.assertIn("concurrency", plan["compatibility"]["detected_features"])
        self.assertIn("environment_protection", plan["compatibility"]["detected_features"])
        self.assertIn("matrix_or_parallelism", plan["compatibility"]["detected_features"])
        self.assertIn("artifacts", plan["compatibility"]["detected_features"])
        self.assertIn("cross_provider_semantic_equivalence_not_proven", plan["compatibility"]["reasons"])

    def test_action_implementation_has_no_assumed_gitlab_equivalent(self):
        plan = MODULE.assess(
            self.root, Path(".github/workflows/build.yml"),
            "github_actions", "gitlab_ci", "action_implementation",
        )
        self.assertEqual(plan["compatibility"]["status"], "unsupported")
        self.assertIn(
            "asset_kind_has_no_native_equivalent_in_target_provider",
            plan["compatibility"]["reasons"],
        )

    def test_invalid_yaml_is_blocked_without_echoing_source(self):
        self.source.write_text("secret: SHOULD_NOT_BE_SERIALIZED\njobs: [broken\n", encoding="utf-8")
        plan = MODULE.assess(
            self.root, Path(".github/workflows/build.yml"),
            "github_actions", "gitlab_ci", "pipeline",
        )
        serialized = json.dumps(plan)
        self.assertEqual(plan["compatibility"]["status"], "blocked")
        self.assertIn("source_yaml_invalid", plan["compatibility"]["reasons"])
        self.assertNotIn("SHOULD_NOT_BE_SERIALIZED", serialized)

    def test_secret_values_are_not_in_assessment_output(self):
        self.source.write_text("""jobs:
  deploy:
    env:
      DEPLOY_TOKEN: literal-secret-value
    steps:
      - run: echo secrets.DEPLOY_TOKEN
""", encoding="utf-8")
        plan = MODULE.assess(
            self.root, Path(".github/workflows/build.yml"),
            "github_actions", "gitlab_ci", "pipeline",
        )
        serialized = json.dumps(plan)
        self.assertNotIn("literal-secret-value", serialized)
        self.assertNotIn("DEPLOY_TOKEN", serialized)
        self.assertFalse(plan["secret_values_collected"])

    def test_source_path_cannot_escape_root_or_follow_symlink(self):
        outside = self.root.parent / "outside.yml"
        outside.write_text("jobs: {}\n", encoding="utf-8")
        try:
            with self.assertRaises(MODULE.PlanError):
                MODULE.assess(
                    self.root, outside, "github_actions", "github_actions", "pipeline"
                )
        finally:
            outside.unlink(missing_ok=True)

        link = self.root / "linked.yml"
        link.symlink_to(self.source)
        with self.assertRaises(MODULE.PlanError):
            MODULE.assess(
                self.root, Path("linked.yml"), "github_actions", "github_actions", "pipeline"
            )

    def test_plan_id_is_deterministic(self):
        args = (self.root, Path(".github/workflows/build.yml"),
                "github_actions", "github_actions", "pipeline")
        first = MODULE.assess(*args)
        second = MODULE.assess(*args)
        self.assertEqual(first["plan_id"], second["plan_id"])

    def test_schema_declares_non_mutating_contract(self):
        schema_path = Path(__file__).resolve().parents[1] / "schema" / "automation-portability-plan.schema.json"
        schema = json.loads(schema_path.read_text(encoding="utf-8"))
        self.assertIs(schema["properties"]["writes_performed"]["const"], False)
        self.assertIs(schema["properties"]["automation_executed"]["const"], False)
        self.assertIs(schema["properties"]["dry_run"]["const"], True)


if __name__ == "__main__":
    unittest.main()
