import copy, importlib.util, json, pathlib, unittest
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
        other["coverage"] = {"complete": False, "scanned_entries": 2, "unavailable_paths": ["private/"]}
        self.assertEqual(main_tree.compare(self.snapshot, other)["status"], "unknown")
    def test_case_fold_collision_rejected(self):
        other = copy.deepcopy(self.snapshot)
        other["entries"].append({"path": "readme.MD", "mode": "100644", "type": "blob", "sha": "5"*40, "ownership": {"class": "unknown", "evidence": []}})
        other["coverage"]["scanned_entries"] = 3
        self.assertTrue(any("case-fold collision" in e for e in main_tree.validate(other)))
    def test_changed_blob_is_drift(self):
        other = copy.deepcopy(self.snapshot)
        other["entries"][0]["sha"] = "5"*40
        result = main_tree.compare(self.snapshot, other)
        self.assertEqual(result["status"], "drift")
        self.assertEqual(result["changed"][0]["path"], "README.md")
    def test_different_repository_identity_is_unknown(self):
        other = copy.deepcopy(self.snapshot)
        other["repository"]["id"] = "other"
        self.assertEqual(main_tree.compare(self.snapshot, other)["status"], "unknown")

if __name__ == "__main__":
    unittest.main()
