import importlib.util
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("directory_inventory", ROOT / "scripts" / "directory_inventory.py")
MODULE = importlib.util.module_from_spec(SPEC)
assert SPEC.loader
SPEC.loader.exec_module(MODULE)


class DirectoryInventoryTests(unittest.TestCase):
    def test_classification_is_conservative_and_path_only(self):
        self.assertEqual(MODULE.classify_directory("src/kernel"), "source_candidate_unverified")
        self.assertEqual(MODULE.classify_directory("vendor/libfoo"), "vendored_or_imported_candidate")
        self.assertEqual(MODULE.classify_directory("build/output"), "generated_or_cache_candidate")
        self.assertEqual(MODULE.classify_directory("unknown/area"), "unclassified")

    def test_inventory_counts_tracked_entries_and_gitlinks(self):
        report = MODULE.inventory_directories([
            {"path": "src/main.py", "type": "blob", "mode": "100644"},
            {"path": "src/lib/util.py", "type": "blob", "mode": "100644"},
            {"path": "src/child", "type": "commit", "mode": "160000"},
            {"path": "docs/readme.md", "type": "blob", "mode": "100644"},
            {"path": "src", "type": "tree", "mode": "040000"},
        ])
        by_path = {item["path"]: item for item in report["directories"]}
        self.assertEqual(report["directory_count"], 4)
        self.assertEqual(by_path["src"]["tracked_entries"], 3)
        self.assertEqual(by_path["src"]["blobs"], 2)
        self.assertEqual(by_path["src"]["gitlinks"], 1)
        self.assertEqual(by_path["src/child"]["tracked_entries"], 1)
        self.assertEqual(by_path["src/child"]["gitlinks"], 1)
        self.assertEqual(by_path["src/child"]["ownership"], "unassigned")
        self.assertEqual(by_path["src/child"]["provenance"], "unknown")
        self.assertTrue(by_path["src/child"]["classification_is_heuristic"])

    def test_empty_tree_has_empty_directory_inventory(self):
        self.assertEqual(MODULE.inventory_directories([])["directories"], [])


if __name__ == "__main__":
    unittest.main()
