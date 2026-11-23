import importlib.util
import unittest

SPEC = importlib.util.spec_from_file_location(
    "submodule_repair_plan",
    "scripts/plan-submodule-repairs.py",
)
MODULE = importlib.util.module_from_spec(SPEC)
assert SPEC.loader
SPEC.loader.exec_module(MODULE)


class RepairPlanTests(unittest.TestCase):
    def record(self, content, links, status="warning"):
        return {
            "repository": "ExampleOrg/demo",
            "status": status,
            "head": "a" * 40,
            "tree": "b" * 40,
            "gitmodules": {"present": bool(content), "blob_sha": "c" * 40, "content": content, "error": None},
            "gitlinks": links,
        }

    def test_declaration_without_gitlink_is_review_only(self):
        record = self.record('[submodule "child"]\n path = vendor/child\n url = https://github.com/Example/Child.git\n', [])
        result = MODULE.plan_repository(record)
        self.assertEqual(result["status"], "review_required")
        self.assertEqual(result["suggestions"][0]["code"], "declaration_without_gitlink")
        self.assertIsNone(result["suggestions"][0]["proposed_mutation"])
        self.assertEqual(result["expected_old_state"]["head"], "a" * 40)

    def test_gitlink_without_declaration_is_review_only(self):
        result = MODULE.plan_repository(self.record(None, [{"path": "vendor/child", "commit": "d" * 40}]))
        self.assertEqual(result["suggestions"][0]["code"], "gitlink_without_declaration")
        self.assertIsNone(result["suggestions"][0]["proposed_mutation"])

    def test_matching_declaration_and_gitlink_has_no_structural_suggestion(self):
        content = '[submodule "child"]\n path = vendor/child\n url = https://github.com/Example/Child.git\n'
        result = MODULE.plan_repository(self.record(content, [{"path": "vendor/child", "commit": "d" * 40}]))
        self.assertEqual(result["status"], "no_structural_drift_detected")
        self.assertEqual(result["suggestions"], [])

    def test_incomplete_inventory_is_blocked_not_clean(self):
        result = MODULE.plan_repository(self.record(None, [], status="unavailable"))
        self.assertEqual(result["status"], "blocked")
        self.assertEqual(result["suggestions"], [])

    def test_unsafe_path_blocks_plan(self):
        content = '[submodule "bad"]\n path = ../outside\n url = https://example.com/repo.git\n'
        result = MODULE.plan_repository(self.record(content, []))
        self.assertEqual(result["status"], "blocked")
        self.assertEqual(result["suggestions"], [])

    def test_invalid_gitmodules_blocks_plan(self):
        record = self.record('[submodule "bad"\n path = vendor/bad\n', [])
        result = MODULE.plan_repository(record)
        self.assertEqual(result["status"], "blocked")

    def test_plan_id_is_deterministic(self):
        report = {"read_only": True, "schema_version": 1, "registry": "registry.yml",
                  "repositories": [self.record(None, [])]}
        self.assertEqual(MODULE.build_plan(report)["plan_id"], MODULE.build_plan(report)["plan_id"])

    def test_non_read_only_input_is_rejected(self):
        with self.assertRaises(ValueError):
            MODULE.build_plan({"read_only": False, "repositories": []})


if __name__ == "__main__":
    unittest.main()
