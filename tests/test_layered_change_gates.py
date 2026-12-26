from __future__ import annotations

import importlib.util
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("layered_change_gates", ROOT / "scripts" / "layered_change_gates.py")
MODULE = importlib.util.module_from_spec(SPEC)
assert SPEC and SPEC.loader
sys.modules[SPEC.name] = MODULE
SPEC.loader.exec_module(MODULE)

HEAD = "a" * 40
BASE = "b" * 40


def fixture():
    request = {
        "provider": "github", "request_id": "42", "state": "open", "draft": False,
        "source_project": "contributor/repo", "target_project": "owner/repo",
        "source_branch": "feature", "target_branch": "main", "author": "contributor",
        "expected_head_sha": HEAD, "expected_target_sha": BASE,
    }
    return {
        "schema_version": 1, "evaluation_time": "2026-12-20T00:10:00Z", "request": request,
        "policy": {"allowed_target_branches": ["main"], "expected_target_project": "owner/repo",
                  "max_evidence_age_seconds": 3600},
        "capacity": {"observed_at": "2026-12-20T00:00:00Z", "api_available": True,
                     "runner_available": True, "queue_healthy": True,
                     "quota_remaining": 900, "minimum_quota": 400},
        "branch": {"observed_at": "2026-12-20T00:00:00Z",
                   "source_project": "contributor/repo", "source_branch": "feature",
                   "source_sha": HEAD, "source_ref_exists": True,
                   "target_project": "owner/repo", "target_branch": "main",
                   "target_sha": BASE, "target_ref_exists": True,
                   "comparison_consistent": True, "protected": True},
        "head": {"head_sha": HEAD, "base_sha": BASE,
                 "required_checks": [{"name": "unit-tests", "workflow_identity": "ci.yml",
                                      "run_id": 1234, "run_attempt": 2}],
                 "checks": [{"name": "unit-tests", "repository": "owner/repo",
                             "event": "pull_request", "workflow_identity": "ci.yml",
                             "run_id": 1234, "run_attempt": 2, "observed_at": "2026-12-20T00:00:00Z",
                             "head_sha": HEAD, "base_sha": BASE,
                             "status": "completed", "conclusion": "success"}]},
    }


class LayeredGateTests(unittest.TestCase):
    def test_complete_exact_head_evidence_passes(self):
        report = MODULE.evaluate(fixture())
        self.assertEqual(report["overall"], "pass")
        self.assertEqual(report["capacity"]["status"], "ready")
        self.assertEqual(report["request_policy"]["status"], "eligible")
        self.assertEqual(report["branch"]["status"], "valid")
        self.assertEqual(report["head_evidence"]["status"], "passed")
        self.assertTrue(report["read_only"])
        self.assertFalse(report["provider_mutations"])

    def test_capacity_ready_is_not_code_correctness(self):
        data = fixture()
        data["head"]["checks"][0]["conclusion"] = "failure"
        report = MODULE.evaluate(data)
        self.assertEqual(report["capacity"]["status"], "ready")
        self.assertEqual(report["head_evidence"]["status"], "failure")
        self.assertEqual(report["overall"], "block")

    def test_low_quota_is_constrained_not_pass(self):
        data = fixture()
        data["capacity"]["quota_remaining"] = 10
        report = MODULE.evaluate(data)
        self.assertEqual(report["capacity"]["status"], "constrained")
        self.assertEqual(report["overall"], "defer")

    def test_unavailable_capacity_is_distinct(self):
        data = fixture()
        data["capacity"]["runner_available"] = False
        report = MODULE.evaluate(data)
        self.assertEqual(report["capacity"]["status"], "unavailable")
        self.assertEqual(report["overall"], "defer")

    def test_missing_capacity_is_unknown(self):
        data = fixture()
        data["capacity"] = None
        self.assertEqual(MODULE.evaluate(data)["capacity"]["status"], "unknown")

    def test_unknown_provider_is_not_accepted(self):
        data = fixture()
        data["request"]["provider"] = "gitea"
        self.assertNotEqual(MODULE.evaluate(data)["request_policy"]["status"], "eligible")

    def test_disallowed_target_branch_is_blocked(self):
        data = fixture()
        data["request"]["target_branch"] = "release"
        self.assertEqual(MODULE.evaluate(data)["request_policy"]["status"], "blocked")

    def test_draft_or_closed_request_is_blocked(self):
        for field, value in (("draft", True), ("state", "closed")):
            data = fixture()
            data["request"][field] = value
            self.assertEqual(MODULE.evaluate(data)["request_policy"]["status"], "blocked")

    def test_branch_identity_mismatch_is_invalid(self):
        data = fixture()
        data["branch"]["target_project"] = "attacker/repo"
        self.assertEqual(MODULE.evaluate(data)["branch"]["status"], "invalid")

    def test_base_sha_change_is_stale(self):
        data = fixture()
        data["branch"]["target_sha"] = "c" * 40
        self.assertEqual(MODULE.evaluate(data)["branch"]["status"], "stale")

    def test_missing_ref_and_inconsistent_comparison_fail_closed(self):
        for field, value in (("source_ref_exists", False), ("comparison_consistent", False)):
            data = fixture()
            data["branch"][field] = value
            self.assertNotEqual(MODULE.evaluate(data)["branch"]["status"], "valid")

    def test_missing_required_check_is_missing(self):
        data = fixture()
        data["head"]["checks"] = []
        self.assertEqual(MODULE.evaluate(data)["head_evidence"]["status"], "missing")

    def test_skipped_required_check_is_not_success(self):
        data = fixture()
        data["head"]["checks"][0]["conclusion"] = "skipped"
        self.assertEqual(MODULE.evaluate(data)["head_evidence"]["status"], "skipped")

    def test_old_head_check_is_stale(self):
        data = fixture()
        data["head"]["checks"][0]["head_sha"] = "c" * 40
        self.assertEqual(MODULE.evaluate(data)["head_evidence"]["status"], "stale")

    def test_wrong_repository_or_event_is_stale(self):
        for field, value in (("repository", "other/repo"), ("event", "push")):
            data = fixture()
            data["head"]["checks"][0][field] = value
            self.assertEqual(MODULE.evaluate(data)["head_evidence"]["status"], "stale")

    def test_duplicate_check_evidence_is_unknown(self):
        data = fixture()
        data["head"]["checks"].append(dict(data["head"]["checks"][0]))
        self.assertEqual(MODULE.evaluate(data)["head_evidence"]["status"], "unknown")

    def test_pending_check_is_pending(self):
        data = fixture()
        data["head"]["checks"][0]["status"] = "pending"
        self.assertEqual(MODULE.evaluate(data)["head_evidence"]["status"], "pending")

    def test_bad_snapshot_version_is_rejected(self):
        data = fixture()
        data["schema_version"] = 2
        with self.assertRaises(MODULE.GateInputError):
            MODULE.evaluate(data)

    def test_malformed_capacity_policy_and_queue_fail_closed(self):
        for field, value in (("minimum_quota", None), ("queue_healthy", "yes")):
            data = fixture()
            data["capacity"][field] = value
            self.assertEqual(MODULE.evaluate(data)["capacity"]["status"], "unknown")

    def test_non_boolean_protection_evidence_is_unknown(self):
        data = fixture()
        data["branch"]["protected"] = "false"
        self.assertEqual(MODULE.evaluate(data)["branch"]["status"], "unknown")

    def test_duplicate_check_name_is_ambiguous_even_if_one_is_old(self):
        data = fixture()
        old = dict(data["head"]["checks"][0])
        old["head_sha"] = "c" * 40
        data["head"]["checks"].append(old)
        self.assertEqual(MODULE.evaluate(data)["head_evidence"]["status"], "unknown")

    def test_source_sha_must_match_request_head_sha(self):
        data = fixture()
        data["branch"]["source_sha"] = "c" * 40
        self.assertEqual(MODULE.evaluate(data)["branch"]["status"], "stale")

    def test_provider_specific_event_must_match(self):
        data = fixture()
        data["request"]["provider"] = "gitlab"
        self.assertEqual(MODULE.evaluate(data)["head_evidence"]["status"], "stale")

    def test_workflow_identity_and_run_attempt_are_revision_bound(self):
        for field, value in (("workflow_identity", "other.yml"), ("run_id", 1235), ("run_attempt", 1)):
            data = fixture()
            data["head"]["checks"][0][field] = value
            self.assertEqual(MODULE.evaluate(data)["head_evidence"]["status"], "stale")

    def test_missing_check_observation_time_is_unknown(self):
        data = fixture()
        data["head"]["checks"][0].pop("observed_at")
        self.assertEqual(MODULE.evaluate(data)["head_evidence"]["status"], "unknown")

    def test_stale_capacity_observation_is_stale(self):
        data = fixture()
        data["capacity"]["observed_at"] = "2026-12-19T21:00:00Z"
        self.assertEqual(MODULE.evaluate(data)["capacity"]["status"], "stale")
        self.assertEqual(MODULE.evaluate(data)["overall"], "defer")

    def test_stale_branch_observation_is_stale(self):
        data = fixture()
        data["branch"]["observed_at"] = "2026-12-19T21:00:00Z"
        self.assertEqual(MODULE.evaluate(data)["branch"]["status"], "stale")

    def test_stale_head_check_observation_is_stale(self):
        data = fixture()
        data["head"]["checks"][0]["observed_at"] = "2026-12-19T21:00:00Z"
        self.assertEqual(MODULE.evaluate(data)["head_evidence"]["status"], "stale")

    def test_future_observation_time_is_unknown(self):
        data = fixture()
        data["head"]["checks"][0]["observed_at"] = "2026-12-20T00:11:00Z"
        self.assertEqual(MODULE.evaluate(data)["head_evidence"]["status"], "unknown")

    def test_missing_evaluation_time_or_freshness_policy_fails_closed(self):
        data = fixture()
        data.pop("evaluation_time")
        self.assertEqual(MODULE.evaluate(data)["capacity"]["status"], "unknown")
        data = fixture()
        data["policy"].pop("max_evidence_age_seconds")
        self.assertEqual(MODULE.evaluate(data)["head_evidence"]["status"], "unknown")

    def test_naive_or_malformed_timestamp_is_unknown(self):
        for timestamp in ("2026-12-20T00:00:00", "not-a-timestamp"):
            data = fixture()
            data["branch"]["observed_at"] = timestamp
            self.assertEqual(MODULE.evaluate(data)["branch"]["status"], "unknown")

    def test_missing_run_identity_never_passes(self):
        data = fixture()
        data["head"]["required_checks"][0].pop("run_id")
        data["head"]["checks"][0].pop("run_id")
        self.assertEqual(MODULE.evaluate(data)["head_evidence"]["status"], "stale")


if __name__ == "__main__":
    unittest.main()
