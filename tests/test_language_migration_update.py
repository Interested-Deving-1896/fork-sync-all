import importlib.util
import json
import tempfile
import unittest
from pathlib import Path

MODULE_PATH = Path(__file__).parents[1] / "scripts" / "language-migration-update.py"
spec = importlib.util.spec_from_file_location("language_migration_update", MODULE_PATH)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


class LanguageMigrationUpdateTests(unittest.TestCase):
    def test_numeric_version_classification(self):
        self.assertEqual(module.classify("3.11.8", "3.12.2"), "update_available")
        self.assertEqual(module.classify("v3.12.2", "3.12.2"), "current")
        self.assertEqual(module.classify("3.13.0", "3.12.2"), "newer_than_reference")

    def test_constraints_are_not_misclassified_as_exact_runtime_pins(self):
        self.assertEqual(module.classify(">=3.10", "3.12.2"), "manual_review")
        self.assertEqual(module.classify("^20.0", "22.0.0"), "manual_review")

    def test_go_directive_is_a_minimum_not_an_exact_pin(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "go.mod").write_text("module example.test/demo\\ngo 1.22\\n", encoding="utf-8")
            report = module.scan(root, {"go": {"latest_stable": "1.23.1"}})
            source = report["languages"][0]["sources"][0]
            self.assertEqual(source["declared_version_or_constraint"], ">=1.22")
            self.assertEqual(source["status"], "manual_review")

    def test_missing_release_data_is_not_guessed(self):
        self.assertEqual(module.classify("3.11", None), "release_data_required")
        self.assertEqual(module.classify("stable", "3.12.1"), "manual_review")

    def test_inventory_detects_go_and_python_pins(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "go.mod").write_text("module example.test/demo\ngo 1.22\n", encoding="utf-8")
            (root / ".python-version").write_text("3.11.8\n", encoding="utf-8")
            report = module.scan(root, {"go": {"latest_stable": "1.23.1"}, "python": {"latest_stable": "3.12.2"}})
            by_id = {item["language_id"]: item for item in report["languages"]}
            self.assertEqual(by_id["go"]["sources"][0]["status"], "update_available")
            self.assertEqual(by_id["python"]["sources"][0]["status"], "update_available")

    def test_scan_does_not_descend_into_vendor_or_node_modules(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            ignored = root / "vendor"
            ignored.mkdir()
            (ignored / ".python-version").write_text("3.9.0", encoding="utf-8")
            self.assertEqual(module.scan(root)["languages"], [])


if __name__ == "__main__":
    unittest.main()
