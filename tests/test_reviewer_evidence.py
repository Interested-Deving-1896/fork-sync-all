import importlib.util
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "reviewer" / "review-evidence.py"
SPEC = importlib.util.spec_from_file_location("review_evidence", SCRIPT)
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)

SHA_A = "a" * 40
SHA_B = "b" * 40


def evidence(**overrides):
    data = {
        "schema_version": 1, "repository": "owner/repo", "pull_request": 7,
        "head_sha": SHA_A, "base_sha": SHA_B, "author": "maintainer",
        "checks": [{"name": "unit", "state": "success"}],
        "tests": {"executed": True, "result": "passed"},
        "findings": [],
        "governance": {"authorization_recorded": True, "independent_human_review": False}
    }
    data.update(overrides)
    return data


class ReviewerEvidenceTests(unittest.TestCase):
    def test_clean_evidence_is_advisory_not_approval(self):
        report = MODULE.build_report(evidence())
        self.assertEqual(report["disposition"], "advisory_clear")
        self.assertEqual(report["merge_gate"], "not_satisfied_independent_review_required")
        self.assertIsNone(report["approval"])
        self.assertFalse(report["merge_authorized"])

    def test_failed_check_blocks(self):
        data = evidence(checks=[{"name": "policy", "state": "failure"}])
        self.assertEqual(MODULE.build_report(data)["disposition"], "block")

    def test_critical_finding_blocks(self):
        finding = {"id": "SEC-1", "severity": "critical", "title": "Unsafe token flow",
                   "evidence": "Fixture demonstrates untrusted input reaches privileged step",
                   "confidence": "high"}
        self.assertEqual(MODULE.build_report(evidence(findings=[finding]))["disposition"], "block")

    def test_high_finding_needs_attention(self):
        finding = {"id": "GOV-1", "severity": "high", "title": "Missing provenance",
                   "evidence": "No immutable source revision supplied", "confidence": "medium"}
        self.assertEqual(MODULE.build_report(evidence(findings=[finding]))["disposition"], "needs_attention")

    def test_pending_check_needs_attention(self):
        data = evidence(checks=[{"name": "ci", "state": "pending"}])
        self.assertEqual(MODULE.build_report(data)["disposition"], "needs_attention")

    def test_skipped_check_needs_attention(self):
        data = evidence(checks=[{"name": "optional-looking-gate", "state": "skipped"}])
        self.assertEqual(MODULE.build_report(data)["disposition"], "needs_attention")

    def test_unrun_tests_need_attention(self):
        data = evidence(tests={"executed": False, "result": "not_run"})
        self.assertEqual(MODULE.build_report(data)["disposition"], "needs_attention")

    def test_rejects_short_or_non_hex_sha(self):
        with self.assertRaises(MODULE.EvidenceError):
            MODULE.build_report(evidence(head_sha="deadbeef"))

    def test_rejects_unknown_check_state(self):
        with self.assertRaises(MODULE.EvidenceError):
            MODULE.build_report(evidence(checks=[{"name": "ci", "state": "green"}]))

    def test_rejects_boolean_schema_version(self):
        with self.assertRaises(MODULE.EvidenceError):
            MODULE.build_report(evidence(schema_version=True))

    def test_rejects_non_string_check_state_without_crashing(self):
        with self.assertRaises(MODULE.EvidenceError):
            MODULE.build_report(evidence(checks=[{"name": "ci", "state": []}]))

    def test_rejects_non_string_finding_severity_without_crashing(self):
        finding = {"id": "X", "severity": [], "title": "bad", "evidence": "bad", "confidence": "low"}
        with self.assertRaises(MODULE.EvidenceError):
            MODULE.build_report(evidence(findings=[finding]))

    def test_rejects_approval_or_merge_authority(self):
        governance = {"authorization_recorded": True, "independent_human_review": True,
                      "authorize_merge": True}
        with self.assertRaises(MODULE.EvidenceError):
            MODULE.build_report(evidence(governance=governance))

    def test_rejects_boolean_as_pr_number(self):
        with self.assertRaises(MODULE.EvidenceError):
            MODULE.build_report(evidence(pull_request=True))


    def test_review_intent_records_review_genre_outputs_and_actions(self):
        intent = {
            "intent_version": "1.0.0",
            "review_kinds": ["security", "architecture"],
            "review_mode": "combined",
            "review_scope": "pull_request_or_merge_request",
            "expected_outputs": ["findings", "inline_comments", "readiness_report"],
            "required_actions": ["comment", "branch_update", "merge", "assess_merge_readiness"],
            "completion_evidence": ["revision-bound findings", "fresh required-check evidence"]
        }
        report = MODULE.build_report(evidence(review_intent=intent))
        self.assertEqual(report["review_intent_status"], "declared")
        self.assertEqual(report["review_intent"], intent)
        plan = {item["action"]: item for item in report["required_action_plan"]}
        self.assertEqual(plan["comment"]["execution_boundary"],
                         "separate_operation_bound_1011_authorization_required")
        self.assertEqual(plan["branch_update"]["execution_boundary"],
                         "separate_1011_authorization_and_change_review_required")
        self.assertEqual(plan["merge"]["execution_boundary"],
                         "independent_human_approval_and_separate_1011_authorization_required")
        self.assertEqual(plan["merge"]["permitted_actor"],
                         "authorized_human_maintainer_after_independent_approval_and_1011")
        self.assertEqual(plan["comment"]["permitted_actor"],
                         "authorized_provider_executor_after_1011")
        self.assertTrue(all(item["performed_by_reviewer_engine"] is False for item in plan.values()))

    def test_legacy_evidence_without_review_intent_remains_supported(self):
        report = MODULE.build_report(evidence())
        self.assertEqual(report["review_intent_status"], "not_declared")
        self.assertIsNone(report["review_intent"])
        self.assertEqual(report["required_action_plan"], [])

    def test_review_intent_rejects_unknown_action(self):
        intent = {
            "intent_version": "1.0.0",
            "review_kinds": ["security"], "review_mode": "specialist_review",
            "review_scope": "changed_files", "expected_outputs": ["findings"],
            "required_actions": ["bypass_authorization"],
            "completion_evidence": ["exact head SHA"]
        }
        with self.assertRaises(MODULE.EvidenceError):
            MODULE.build_report(evidence(review_intent=intent))

    def test_review_intent_rejects_unknown_fields(self):
        intent = {
            "intent_version": "1.0.0",
            "review_kinds": ["security"], "review_mode": "specialist_review",
            "review_scope": "changed_files", "expected_outputs": ["findings"],
            "required_actions": ["no_change"], "completion_evidence": ["exact head SHA"],
            "merge_authorized": True
        }
        with self.assertRaises(MODULE.EvidenceError):
            MODULE.build_report(evidence(review_intent=intent))

    def test_review_intent_rejects_duplicate_or_empty_taxonomy(self):
        intent = {
            "intent_version": "1.0.0",
            "review_kinds": ["security", "security"], "review_mode": "specialist_review",
            "review_scope": "changed_files", "expected_outputs": ["findings"],
            "required_actions": ["no_change"], "completion_evidence": ["exact head SHA"]
        }
        with self.assertRaises(MODULE.EvidenceError):
            MODULE.build_report(evidence(review_intent=intent))
        intent["review_kinds"] = []
        with self.assertRaises(MODULE.EvidenceError):
            MODULE.build_report(evidence(review_intent=intent))

    def test_review_intent_rejects_malformed_completion_evidence(self):
        intent = {
            "intent_version": "1.0.0",
            "review_kinds": ["security"], "review_mode": "specialist_review",
            "review_scope": "changed_files", "expected_outputs": ["findings"],
            "required_actions": ["no_change"], "completion_evidence": [""]
        }
        with self.assertRaises(MODULE.EvidenceError):
            MODULE.build_report(evidence(review_intent=intent))


if __name__ == "__main__":
    unittest.main()
