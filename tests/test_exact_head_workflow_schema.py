import unittest

from scripts.exact_head import evaluate as evaluate_exact_head
from scripts.workflow_schema_report import evaluate as evaluate_workflow_schema

HEAD = "a" * 40
OTHER = "b" * 40
BASE = "c" * 40


class ExactHeadTests(unittest.TestCase):
    def snapshot(self, **overrides):
        data = {
            "expected_head_sha": HEAD,
            "expected_base_sha": BASE,
            "required_checks": ["unit", "lint"],
            "pagination_complete": True,
            "observations": [
                {"name": "unit", "head_sha": HEAD, "base_sha": BASE, "status": "completed",
                 "conclusion": "success", "run_id": 10, "run_attempt": 1,
                 "observed_at": "2026-11-30T10:00:00Z", "source_ref": "fixture:unit"},
                {"name": "lint", "head_sha": HEAD, "base_sha": BASE, "status": "completed",
                 "conclusion": "success", "run_id": 11, "run_attempt": 1,
                 "observed_at": "2026-11-30T10:01:00Z", "source_ref": "fixture:lint"},
            ],
        }
        data.update(overrides)
        return data

    def test_exact_head_all_required_checks_pass(self):
        result = evaluate_exact_head(self.snapshot())
        self.assertEqual(result["state"], "verified_exact_head")
        self.assertEqual([x["state"] for x in result["checks"]], ["passed", "passed"])

    def test_stale_head_never_satisfies_required_check(self):
        data = self.snapshot(observations=[
            {"name": "unit", "head_sha": OTHER, "base_sha": BASE, "status": "completed",
             "conclusion": "success", "run_id": 10, "observed_at": "2026-11-30T10:00:00Z"}
        ])
        result = evaluate_exact_head(data)
        self.assertEqual(result["state"], "failed")
        self.assertEqual(result["checks"][0]["state"], "wrong_head")

    def test_wrong_base_does_not_pass(self):
        data = self.snapshot(observations=[
            {"name": "unit", "head_sha": HEAD, "base_sha": OTHER, "status": "completed",
             "conclusion": "success", "run_id": 10, "observed_at": "2026-11-30T10:00:00Z"}
        ])
        result = evaluate_exact_head(data)
        self.assertEqual(result["checks"][0]["state"], "wrong_base")

    def test_skipped_check_is_not_success(self):
        data = self.snapshot(observations=[
            {"name": "unit", "head_sha": HEAD, "base_sha": BASE, "status": "completed",
             "conclusion": "skipped", "run_id": 10, "observed_at": "2026-11-30T10:00:00Z"}
        ])
        result = evaluate_exact_head(data)
        self.assertEqual(result["checks"][0]["state"], "skipped")

    def test_incomplete_pagination_is_inconclusive(self):
        result = evaluate_exact_head(self.snapshot(pagination_complete=False))
        self.assertEqual(result["state"], "inconclusive")

    def test_newer_attempt_wins(self):
        data = self.snapshot(observations=[
            {"name": "unit", "head_sha": HEAD, "base_sha": BASE, "status": "completed",
             "conclusion": "failure", "run_id": 10, "run_attempt": 1,
             "observed_at": "2026-11-30T10:00:00Z"},
            {"name": "unit", "head_sha": HEAD, "base_sha": BASE, "status": "completed",
             "conclusion": "success", "run_id": 10, "run_attempt": 2,
             "observed_at": "2026-11-30T10:02:00Z"},
        ])
        result = evaluate_exact_head(data)
        self.assertEqual(result["checks"][0]["state"], "passed")

    def test_abbreviated_sha_rejected(self):
        with self.assertRaises(ValueError):
            evaluate_exact_head(self.snapshot(expected_head_sha="abc123"))


class WorkflowSchemaTests(unittest.TestCase):
    def snapshot(self, **overrides):
        data = {
            "repository": "owner/repo",
            "revision": HEAD,
            "coverage_complete": True,
            "validators": [
                {"id": "gavi", "version": "1.0", "layer": "upstream_schema",
                 "status": "valid", "schema_ref": "github-workflow-schema@pinned",
                 "files": [".github/workflows/ci.yml"]},
                {"id": "yaml-parse", "version": "1.0", "layer": "yaml_syntax",
                 "status": "valid", "files": [".github/workflows/ci.yml"]},
                {"id": "workflow-guards", "version": "1.0", "layer": "local_policy",
                 "status": "valid", "files": [".github/workflows/ci.yml"]},
            ],
        }
        data.update(overrides)
        return data

    def test_all_layers_valid_with_complete_coverage(self):
        result = evaluate_workflow_schema(self.snapshot())
        self.assertEqual(result["state"], "valid")
        self.assertEqual(result["provider_acceptance"], "not_assessed")

    def test_invalid_schema_fails(self):
        data = self.snapshot()
        data["validators"][0]["status"] = "invalid"
        result = evaluate_workflow_schema(data)
        self.assertEqual(result["state"], "invalid")

    def test_incomplete_coverage_is_inconclusive(self):
        result = evaluate_workflow_schema(self.snapshot(coverage_complete=False))
        self.assertEqual(result["state"], "inconclusive")

    def test_provider_acceptance_is_separate(self):
        data = self.snapshot()
        data["validators"].append({
            "id": "provider", "version": "api-v1", "layer": "provider_acceptance",
            "status": "valid", "files": [],
        })
        result = evaluate_workflow_schema(data)
        self.assertEqual(result["state"], "valid")
        self.assertEqual(result["provider_acceptance"], "accepted")

    def test_duplicate_validator_rejected(self):
        data = self.snapshot()
        data["validators"].append(dict(data["validators"][0]))
        with self.assertRaises(ValueError):
            evaluate_workflow_schema(data)


if __name__ == "__main__":
    unittest.main()
