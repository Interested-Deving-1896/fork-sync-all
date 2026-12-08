import importlib.util
import json
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MODULE_PATH = ROOT / "scripts" / "repository_identity_reference_inventory.py"
SPEC = importlib.util.spec_from_file_location("repository_identity_reference_inventory", MODULE_PATH)
inventory = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(inventory)


class RepositoryReferenceInventoryTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        (self.root / ".github" / "workflows").mkdir(parents=True)
        (self.root / "docs").mkdir()
        (self.root / "package.json").write_text(
            '{"name":"fixture","repository":"https://github.com/acme/next"}\n',
            encoding="utf-8")
        (self.root / ".github" / "workflows" / "ci.yml").write_text(
            "uses: acme/next/.github/workflows/build.yml@main\n", encoding="utf-8")
        (self.root / "docs" / "migration.md").write_text(
            "Old backend: acme/legacy\n", encoding="utf-8")
        (self.root / ".env").write_text(
            "TOKEN=acme/next\n", encoding="utf-8")

    def tearDown(self):
        self.temp.cleanup()

    def test_finds_current_and_historical_locators_without_source_lines(self):
        registry = {"repositories": [
            {"current_full_name": "acme/next", "aliases": []},
            {"current_full_name": "acme/legacy", "aliases": ["acme/old"]},
        ]}
        result = inventory.inventory_references(registry, [self.root])
        self.assertEqual(result["status"], "findings")
        self.assertGreaterEqual(result["reference_count"], 3)
        self.assertFalse(result["source_lines_emitted"])
        self.assertNotIn("TOKEN=", json.dumps(result))
        self.assertIn("package-metadata", {x["kind"] for x in result["findings"]})
        self.assertIn("workflow-or-ci", {x["kind"] for x in result["findings"]})
        self.assertIn("documentation", {x["kind"] for x in result["findings"]})

    def test_skips_secret_named_files(self):
        secret_dir = self.root / "credentials"
        secret_dir.mkdir()
        (secret_dir / "notes.md").write_text("acme/next", encoding="utf-8")
        result = inventory.inventory_references(
            {"repositories": [{"current_full_name": "acme/next"}]}, [secret_dir])
        self.assertEqual(result["reference_count"], 0)

    def test_empty_registry_fails_closed(self):
        result = inventory.inventory_references({"repositories": []}, [self.root])
        self.assertEqual(result["status"], "needs-review")


if __name__ == "__main__":
    unittest.main()
