import copy
import importlib.util
import json
import pathlib
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("main_tree", ROOT / "scripts" / "main-tree.py")
main_tree = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(main_tree)
FIXTURE = ROOT / "tests" / "fixtures" / "main-tree" / "minimal-complete.json"


class MainTreeTests(unittest.TestCase):
    def setUp(self):
        self.snapshot = json.loads(FIXTURE.read_text(encoding="utf-8"))

    def test_complete_fixture_validates(self):
        self.assertEqual(main_tree.validate(self.snapshot), [])

    def test_incomplete_scan_is_not_clean(self):
        other = copy.deepcopy(self.snapshot)
        other["coverage"] = {
            "complete": False,
            "scanned_entries": 2,
            "unavailable_paths": ["private/"],
        }
        self.assertEqual(main_tree.compare(self.snapshot, other)["status"], "unknown")

    def test_case_fold_collision_rejected(self):
        other = copy.deepcopy(self.snapshot)
        other["entries"].append({
            "path": "readme.MD",
            "mode": "100644",
            "type": "blob",
            "sha": "5" * 40,
            "ownership": {"class": "unknown", "evidence": []},
        })
        other["coverage"]["scanned_entries"] = 3
        self.assertTrue(any("case-fold collision" in error for error in main_tree.validate(other)))

    def test_changed_blob_is_drift(self):
        other = copy.deepcopy(self.snapshot)
        other["entries"][0]["sha"] = "5" * 40
        result = main_tree.compare(self.snapshot, other)
        self.assertEqual(result["status"], "drift")
        self.assertEqual(result["changed"][0]["path"], "README.md")

    def test_different_repository_identity_is_unknown(self):
        other = copy.deepcopy(self.snapshot)
        other["repository"]["id"] = "other"
        self.assertEqual(main_tree.compare(self.snapshot, other)["status"], "unknown")

    def test_parent_file_directory_collision_rejected(self):
        other = copy.deepcopy(self.snapshot)
        other["entries"].append({
            "path": "README.md/child.txt",
            "mode": "100644",
            "type": "blob",
            "sha": "5" * 40,
            "ownership": {"class": "unknown", "evidence": []},
        })
        other["coverage"]["scanned_entries"] = 3
        self.assertTrue(any("path hierarchy collision" in error for error in main_tree.validate(other)))

    def test_mode_and_object_type_must_agree(self):
        other = copy.deepcopy(self.snapshot)
        other["entries"][0]["mode"] = "160000"
        self.assertTrue(any("requires object type commit" in error for error in main_tree.validate(other)))

    def test_empty_path_segments_and_dot_segments_rejected(self):
        for path in ("a//b", "a/./b", "a/../b", "a/"):
            with self.subTest(path=path):
                other = copy.deepcopy(self.snapshot)
                other["entries"][0]["path"] = path
                self.assertTrue(any("normalized relative POSIX path" in error for error in main_tree.validate(other)))

    def test_boolean_is_not_valid_entry_count(self):
        other = copy.deepcopy(self.snapshot)
        other["coverage"]["scanned_entries"] = True
        self.assertTrue(any("non-negative integer" in error for error in main_tree.validate(other)))

    def test_complete_scan_cannot_list_unavailable_paths(self):
        other = copy.deepcopy(self.snapshot)
        other["coverage"]["unavailable_paths"] = ["restricted/"]
        self.assertTrue(any("complete scans cannot contain unavailable_paths" in error for error in main_tree.validate(other)))

    def test_tree_parent_with_descendant_is_valid(self):
        other = copy.deepcopy(self.snapshot)
        other["entries"][0]["path"] = "docs"
        other["entries"][0]["mode"] = "040000"
        other["entries"][0]["type"] = "tree"
        other["entries"].append({
            "path": "docs/guide.md",
            "mode": "100644",
            "type": "blob",
            "sha": "5" * 40,
            "ownership": {"class": "unknown", "evidence": []},
        })
        other["coverage"]["scanned_entries"] = 3
        self.assertFalse(any("path hierarchy collision" in error for error in main_tree.validate(other)))

    def test_malformed_observation_type_returns_validation_error(self):
        other = copy.deepcopy(self.snapshot)
        other["observed_at"] = 123
        self.assertTrue(any("observed_at" in error for error in main_tree.validate(other)))

    def test_naive_observation_timestamp_is_rejected(self):
        other = copy.deepcopy(self.snapshot)
        other["observed_at"] = "2026-12-21T20:00:00"
        self.assertTrue(any("timezone" in error for error in main_tree.validate(other)))

    def test_unhashable_git_mode_and_ownership_are_rejected(self):
        other = copy.deepcopy(self.snapshot)
        other["entries"][0]["mode"] = []
        other["entries"][0]["ownership"]["class"] = []
        self.assertTrue(any("unsupported Git mode" in error for error in main_tree.validate(other)))
        self.assertTrue(any("ownership" in error for error in main_tree.validate(other)))


if __name__ == "__main__":
    unittest.main()
