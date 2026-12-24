import importlib.util
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

MODULE_PATH = Path(__file__).resolve().parents[1] / "scripts" / "promoted-git-source.py"
SPEC = importlib.util.spec_from_file_location("promoted_git_source", MODULE_PATH)
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)

NOW = datetime(2026, 12, 1, 18, 0, tzinfo=timezone.utc)
COMMIT = "a" * 40
TREE = "b" * 40


def fixture():
    return {
        "schema_version": "1.0",
        "promotion_id": "promotion-test-001",
        "pipeline_cycle": {
            "cycle_id": "cycle-001",
            "status": "success",
            "workflow_run_id": 12345,
            "manifest_revision": "c" * 40,
            "observed_at": "2026-12-01T17:55:00Z",
            "coverage_complete": True,
            "required_stage_ids": ["source-validation", "full-pipeline"],
            "stage_evidence": [
                {"stage_id": stage, "cycle_id": "cycle-001", "conclusion": "success",
                 "commit_sha": COMMIT, "tree_sha": TREE, "evidence_status": "verified",
                 "evidence_refs": [f"https://example.invalid/evidence/{stage}"],
                 "completed_at": "2026-12-01T17:50:00Z"}
                for stage in ["source-validation", "full-pipeline"]
            ]
        },
        "source": {
            "provider": "github",
            "repository": "owner/repository",
            "repository_id": 123,
            "commit_sha": COMMIT,
            "tree_sha": TREE,
            "ref_observed": "refs/heads/main",
            "archive_sha256": "d" * 64,
            "submodules_complete": True,
            "lfs_complete": True,
            "provenance_status": "verified",
            "license_status": "reviewed"
        }
    }


class PromotedGitSourceTests(unittest.TestCase):
    def evaluate(self, data):
        return MODULE.evaluate(data, now=NOW)

    def test_complete_successful_cycle_is_eligible(self):
        result = self.evaluate(fixture())
        self.assertEqual(result["eligibility"], "eligible")
        self.assertEqual(result["verified_stage_count"], 2)
        self.assertFalse(result["provider_mutations"])
        self.assertFalse(result["source_promotion_performed"])

    def test_failed_cycle_is_blocked(self):
        data = fixture()
        data["pipeline_cycle"]["status"] = "failure"
        self.assertEqual(self.evaluate(data)["eligibility"], "blocked")

    def test_skipped_stage_is_blocked(self):
        data = fixture()
        data["pipeline_cycle"]["stage_evidence"][0]["conclusion"] = "skipped"
        self.assertEqual(self.evaluate(data)["eligibility"], "blocked")

    def test_missing_stage_is_blocked(self):
        data = fixture()
        data["pipeline_cycle"]["stage_evidence"].pop()
        self.assertEqual(self.evaluate(data)["eligibility"], "blocked")

    def test_commit_mismatch_is_blocked(self):
        data = fixture()
        data["pipeline_cycle"]["stage_evidence"][0]["commit_sha"] = "e" * 40
        self.assertEqual(self.evaluate(data)["eligibility"], "blocked")

    def test_tree_mismatch_is_blocked(self):
        data = fixture()
        data["pipeline_cycle"]["stage_evidence"][0]["tree_sha"] = "e" * 40
        self.assertEqual(self.evaluate(data)["eligibility"], "blocked")

    def test_wrong_cycle_is_blocked(self):
        data = fixture()
        data["pipeline_cycle"]["stage_evidence"][0]["cycle_id"] = "another-cycle"
        self.assertEqual(self.evaluate(data)["eligibility"], "blocked")

    def test_unverified_evidence_is_blocked(self):
        data = fixture()
        data["pipeline_cycle"]["stage_evidence"][0]["evidence_status"] = "unverified"
        self.assertEqual(self.evaluate(data)["eligibility"], "blocked")

    def test_stale_cycle_is_blocked(self):
        data = fixture()
        data["pipeline_cycle"]["observed_at"] = "2026-11-29T00:00:00Z"
        self.assertEqual(self.evaluate(data)["eligibility"], "blocked")

    def test_incomplete_submodule_closure_is_blocked(self):
        data = fixture()
        data["source"]["submodules_complete"] = False
        self.assertEqual(self.evaluate(data)["eligibility"], "blocked")

    def test_incomplete_lfs_closure_is_blocked(self):
        data = fixture()
        data["source"]["lfs_complete"] = False
        self.assertEqual(self.evaluate(data)["eligibility"], "blocked")

    def test_unreviewed_licenses_are_blocked(self):
        data = fixture()
        data["source"]["license_status"] = "unreviewed"
        self.assertEqual(self.evaluate(data)["eligibility"], "blocked")

    def test_missing_evidence_reference_is_blocked(self):
        data = fixture()
        data["pipeline_cycle"]["stage_evidence"][0]["evidence_refs"] = []
        self.assertEqual(self.evaluate(data)["eligibility"], "blocked")

    def test_duplicate_stage_ids_are_blocked(self):
        data = fixture()
        data["pipeline_cycle"]["stage_evidence"].append(data["pipeline_cycle"]["stage_evidence"][0])
        self.assertEqual(self.evaluate(data)["eligibility"], "blocked")

    def test_incomplete_coverage_is_blocked(self):
        data = fixture()
        data["pipeline_cycle"]["coverage_complete"] = False
        self.assertEqual(self.evaluate(data)["eligibility"], "blocked")


    def test_boolean_workflow_run_id_is_rejected(self):
        data = fixture()
        data["pipeline_cycle"]["workflow_run_id"] = True
        self.assertEqual(self.evaluate(data)["eligibility"], "blocked")

    def test_boolean_repository_id_is_rejected(self):
        data = fixture()
        data["source"]["repository_id"] = True
        self.assertEqual(self.evaluate(data)["eligibility"], "blocked")

    def test_null_repository_is_blocked_without_exception(self):
        data = fixture()
        data["source"]["repository"] = None
        self.assertEqual(self.evaluate(data)["eligibility"], "blocked")

    def test_non_string_evidence_reference_is_rejected(self):
        data = fixture()
        data["pipeline_cycle"]["stage_evidence"][0]["evidence_refs"] = [None]
        self.assertEqual(self.evaluate(data)["eligibility"], "blocked")

    def test_future_stage_completion_is_blocked(self):
        data = fixture()
        data["pipeline_cycle"]["stage_evidence"][0]["completed_at"] = "2026-12-01T18:10:00Z"
        self.assertEqual(self.evaluate(data)["eligibility"], "blocked")

    def test_invalid_source_sha_type_is_blocked(self):
        data = fixture()
        data["source"]["commit_sha"] = 123
        self.assertEqual(self.evaluate(data)["eligibility"], "blocked")


if __name__ == "__main__":
    unittest.main()
