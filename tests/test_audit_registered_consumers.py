import base64
import importlib.util
import tempfile
import unittest
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
SPEC = importlib.util.spec_from_file_location("remote_inventory", ROOT / "scripts" / "audit-registered-consumers.py")
MODULE = importlib.util.module_from_spec(SPEC)
assert SPEC.loader
SPEC.loader.exec_module(MODULE)

class RemoteInventoryTests(unittest.TestCase):
    def test_unqualified_and_qualified_names_preserve_owner(self):
        self.assertEqual(MODULE.resolve_repository("demo"), "Interested-Deving-1896/demo")
        self.assertEqual(MODULE.resolve_repository("OtherOrg/demo"), "OtherOrg/demo")

    def test_invalid_names_are_rejected(self):
        for name in ("", "/demo", "org/", "a/b/c"):
            with self.subTest(name=name), self.assertRaises(ValueError):
                MODULE.resolve_repository(name)

    def test_registry_metadata_is_preserved_and_duplicates_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "registry.yml"
            path.write_text("consumers:\n  - name: demo\n    tier: protected\n    disabled: true\n")
            items = MODULE.load_consumers(path)
            self.assertEqual(items[0]["tier"], "protected")
            self.assertEqual(items[0]["repository"], "Interested-Deving-1896/demo")
            path.write_text("consumers:\n  - name: demo\n  - name: Interested-Deving-1896/demo\n")
            with self.assertRaises(ValueError):
                MODULE.load_consumers(path)

    def test_disabled_entry_is_not_queried(self):
        entry = {"name":"demo","repository":"Interested-Deving-1896/demo","disabled":True}
        def unexpected(_):
            raise AssertionError("disabled consumer must not be queried")
        self.assertEqual(MODULE.inspect_consumer(entry, unexpected)["status"], "disabled")

    def test_inventory_pins_default_branch_head_and_gitlink(self):
        calls = []
        gm = '[submodule "child"]\n\tpath = vendor/child\n'
        blob = base64.b64encode(gm.encode()).decode()
        def fake_get(path):
            calls.append(path)
            if path == "/repos/Interested-Deving-1896/demo":
                return {"default_branch":"trunk","archived":False,"private":False}
            if path == "/repos/Interested-Deving-1896/demo/commits/trunk":
                return {"sha":"a"*40,"commit":{"tree":{"sha":"b"*40}}}
            if path == "/repos/Interested-Deving-1896/demo/git/trees/" + "b"*40 + "?recursive=1":
                return {"truncated":False,"tree":[
                    {"path":".gitmodules","type":"blob","sha":"c"*40},
                    {"path":"vendor/child","type":"commit","mode":"160000","sha":"d"*40},
                    {"path":"src/main.py","type":"blob","mode":"100644","sha":"e"*40}]}
            if path == "/repos/Interested-Deving-1896/demo/git/blobs/" + "c"*40:
                return {"content":blob,"encoding":"base64"}
            raise AssertionError(path)
        entry={"name":"demo","repository":"Interested-Deving-1896/demo"}
        record=MODULE.inspect_consumer(entry,fake_get)
        self.assertEqual(record["status"],"complete")
        self.assertEqual(record["default_branch"],"trunk")
        self.assertEqual(record["head"],"a"*40)
        self.assertEqual(record["gitlinks"],[{"path":"vendor/child","commit":"d"*40}])
        self.assertEqual(record["counts"]["directories"],3)
        self.assertEqual({d["path"] for d in record["directories"]["directories"]},{"vendor","vendor/child","src"})
        self.assertIn("vendor/child",record["gitmodules"]["content"])
        self.assertEqual(len(calls),4)

    def test_gitmodules_parser_preserves_path_and_url_metadata(self):
        parsed = MODULE.parse_gitmodules_paths('[submodule "child"]\\n\\tpath = vendor/child\\n\\turl = https://example.invalid/child.git\\n')
        self.assertEqual(parsed["vendor/child"]["name"], '"child"')
        self.assertEqual(parsed["vendor/child"]["url"], "https://example.invalid/child.git")

    def test_manifest_reconciliation_reports_divergence_without_mutation(self):
        result = MODULE.reconcile_remote_manifest(
            {"submodules":[{"name":"child","path":"modules/child"}],
             "subtrees":[{"name":"vendor","prefix":"vendor/project"}]},
            {"modules/other":{}},
            {"modules/other","vendor/orphan"},
            {"vendor/project"},
        )
        kinds = {item["kind"] for item in result["findings"]}
        self.assertIn("manifest_submodule_missing_gitmodules", kinds)
        self.assertIn("gitmodules_submodule_missing_manifest", kinds)
        self.assertIn("manifest_submodule_missing_gitlink", kinds)
        self.assertIn("gitlink_missing_manifest_submodule", kinds)
        self.assertFalse(result["consistent"])

    def test_inaccessible_or_missing_is_not_reported_as_absent(self):
        def missing(_):
            raise MODULE.ApiError(404,"Not Found")
        entry={"name":"demo","repository":"Interested-Deving-1896/demo"}
        self.assertEqual(MODULE.inspect_consumer(entry,missing)["status"],"not_found_or_inaccessible")

    def test_truncated_tree_is_partial_unavailable(self):
        def fake_get(path):
            if path.endswith("/demo"):
                return {"default_branch":"main"}
            if path.endswith("/commits/main"):
                return {"sha":"a"*40,"commit":{"tree":{"sha":"b"*40}}}
            return {"truncated":True,"tree":[]}
        entry={"name":"demo","repository":"Interested-Deving-1896/demo"}
        record=MODULE.inspect_consumer(entry,fake_get)
        self.assertEqual(record["status"],"unavailable")

    def test_report_coverage_excludes_disabled_from_query_count(self):
        entries=[
            {"name":"demo","repository":"Interested-Deving-1896/demo","disabled":True},
        ]
        report=MODULE.build_report(entries,lambda _: {})
        self.assertEqual(report["queried_repositories"],0)
        self.assertEqual(report["coverage"]["incomplete"],0)

if __name__ == "__main__":
    unittest.main()
