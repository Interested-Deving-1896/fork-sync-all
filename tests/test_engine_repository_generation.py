import unittest

from fsa.engine_repository_generation import (
    ExportPlanError,
    build_export_plan,
    compare_export_digests,
)

COMMIT = "a" * 40
SNAPSHOT = {"repository": "Interested-Deving-1896/fork-sync-all", "ref": "main", "commit": COMMIT}


def entry(**overrides):
    value = {
        "engine_id": "sample-engine",
        "display_name": "Sample Engine",
        "lifecycle_state": "eligible",
        "repository_name": "sample-engine",
        "source_path": "engines/sample",
        "license": "GPL-3.0",
        "export_paths": ["LICENSE", "README.md", "src/engine.py"],
    }
    value.update(overrides)
    return value


class EngineRepositoryGenerationTests(unittest.TestCase):
    def test_plan_is_deterministic(self):
        first = build_export_plan([entry()], source_snapshot=SNAPSHOT)
        second = build_export_plan([entry()], source_snapshot=SNAPSHOT)
        self.assertEqual(first, second)
        self.assertEqual(first["side_effects"], "none")
        self.assertFalse(first["provider_writes"])

    def test_non_eligible_entries_are_not_exported(self):
        plan = build_export_plan(
            [entry(lifecycle_state="pending")], source_snapshot=SNAPSHOT
        )
        self.assertEqual(plan["exports"], [])
        self.assertEqual(plan["skipped"], [{"engine_id": "sample-engine", "reason": "pending"}])

    def test_duplicate_engine_ids_fail(self):
        with self.assertRaises(ExportPlanError):
            build_export_plan([entry(), entry(repository_name="sample-engine-two")], source_snapshot=SNAPSHOT)

    def test_repository_name_collision_fails(self):
        with self.assertRaises(ExportPlanError):
            build_export_plan(
                [entry(engine_id="engine-one"), entry(engine_id="engine-two")],
                source_snapshot=SNAPSHOT,
            )

    def test_parent_path_fails(self):
        with self.assertRaises(ExportPlanError):
            build_export_plan([entry(export_paths=["../secret", "LICENSE"])], source_snapshot=SNAPSHOT)

    def test_sensitive_path_fails(self):
        with self.assertRaises(ExportPlanError):
            build_export_plan([entry(export_paths=["LICENSE", ".env", "README.md"])], source_snapshot=SNAPSHOT)

    def test_license_must_be_in_export_set(self):
        with self.assertRaises(ExportPlanError):
            build_export_plan([entry(export_paths=["README.md"])], source_snapshot=SNAPSHOT)

    def test_missing_registry_fields_fail_closed(self):
        with self.assertRaises(ExportPlanError):
            build_export_plan([{"engine_id": "sample-engine"}], source_snapshot=SNAPSHOT)

    def test_drift_is_reported_not_reconciled(self):
        self.assertEqual(compare_export_digests("a" * 64, "b" * 64), "drift_detected")
        self.assertEqual(compare_export_digests("a" * 64, "a" * 64), "in_sync")


if __name__ == "__main__":
    unittest.main()
