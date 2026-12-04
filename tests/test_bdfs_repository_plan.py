import importlib.util
import unittest
from pathlib import Path

MODULE_PATH = Path(__file__).resolve().parents[1] / "scripts" / "bdfs-repository-plan.py"
SPEC = importlib.util.spec_from_file_location("bdfs_repository_plan", MODULE_PATH)
planner = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(planner)
COMMIT = "a" * 40

def fixture():
    return {
        "source": {"url": "https://github.com/example/project", "ref": "refs/heads/main", "commit": COMMIT},
        "inventory": {"paths": ["package.json", "src/app.py", "bdfs/package-recipe.json"]},
        "recipe": {"path": "bdfs/package-recipe.json", "sha256": "b" * 64},
        "targets": [{"os": "linux", "distribution": "debian", "release": "stable", "architecture": "x86_64", "abi": "gnu", "formats": ["deb", "appimage"]}],
    }

class RepositoryPlanTests(unittest.TestCase):
    def test_ready_plan_is_explicitly_non_executing(self):
        result = planner.build_plan(fixture())
        self.assertEqual(result["decision"], "plan_ready")
        self.assertFalse(result["execution_enabled"])
        self.assertFalse(result["mutation_enabled"])
        self.assertEqual(result["recipe"]["status"], "declared_unvalidated")
    def test_missing_recipe_requires_bdfs_recipe(self):
        data = fixture(); data.pop("recipe")
        self.assertEqual(planner.build_plan(data)["decision"], "requires_bdfs_recipe")
    def test_unknown_layout_requires_explicit_classification(self):
        data = fixture(); data["inventory"]["paths"] = ["LICENSE", "README.md"]; data.pop("recipe")
        self.assertEqual(planner.build_plan(data)["decision"], "requires_explicit_classification")
    def test_full_commit_required(self):
        data = fixture(); data["source"]["commit"] = "main"
        with self.assertRaises(planner.PlanError): planner.build_plan(data)
    def test_path_traversal_rejected(self):
        data = fixture(); data["inventory"]["paths"].append("../outside")
        with self.assertRaises(planner.PlanError): planner.build_plan(data)
    def test_recipe_must_be_in_inventory(self):
        data = fixture(); data["recipe"]["path"] = "missing/recipe.json"
        with self.assertRaises(planner.PlanError): planner.build_plan(data)
    def test_unsupported_format_blocks_plan(self):
        data = fixture(); data["targets"][0]["formats"] = ["deb", "msix"]
        result = planner.build_plan(data)
        self.assertEqual(result["decision"], "blocked_unsupported_target")
        self.assertEqual(result["targets"][0]["unsupported_formats"], ["msix"])
    def test_unknown_architecture_is_not_guessed(self):
        data = fixture(); data["targets"][0]["architecture"] = "mips64"
        result = planner.build_plan(data)
        self.assertEqual(result["decision"], "blocked_unsupported_target")
        self.assertEqual(result["targets"][0]["status"], "unsupported_architecture")
    def test_unknown_literal_architecture_is_blocked(self):
        data = fixture(); data["targets"][0]["architecture"] = "unknown"
        result = planner.build_plan(data)
        self.assertEqual(result["decision"], "blocked_unsupported_target")
        self.assertEqual(result["targets"][0]["status"], "unsupported_architecture")
    def test_generic_apk_is_rejected_as_ambiguous(self):
        data = fixture(); data["targets"][0]["formats"] = ["apk"]
        result = planner.build_plan(data)
        self.assertEqual(result["decision"], "blocked_unsupported_target")
        self.assertEqual(result["targets"][0]["unsupported_formats"], ["apk"])
    def test_alpine_and_android_apk_are_distinct_supported_identifiers(self):
        data = fixture(); data["targets"][0]["formats"] = ["alpine-apk", "android-apk"]
        result = planner.build_plan(data)
        self.assertEqual(result["decision"], "plan_ready")
        self.assertEqual(result["targets"][0]["formats"], ["alpine-apk", "android-apk"])
    def test_empty_output_formats_block_package_plan(self):
        data = fixture(); data["targets"][0]["formats"] = []
        result = planner.build_plan(data)
        self.assertEqual(result["decision"], "blocked_unsupported_target")
        self.assertEqual(result["targets"][0]["status"], "missing_output_formats")
    def test_conflicting_markers_remain_unknown(self):
        kind, _ = planner.classify(["package.json", "action.yml"])
        self.assertEqual(kind, "unknown")
    def test_generic_build_manifest_is_not_misclassified(self):
        kind, _ = planner.classify(["pyproject.toml", "src/module.py"])
        self.assertEqual(kind, "unknown")

if __name__ == "__main__":
    unittest.main()
