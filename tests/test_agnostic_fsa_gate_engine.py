"""Adversarial tests for the offline Agnostic FSA Gate Engine."""
import importlib.util
import pathlib
import unittest

ROOT = pathlib.Path(__file__).parents[1]
MODULE = ROOT / "engines" / "agnostic_fsa_gate_engine.py"
SPEC = importlib.util.spec_from_file_location("agnostic_fsa_gate_engine", MODULE)
ENGINE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(ENGINE)

NOW = "2026-12-23T17:00:00Z"
SUBJECT = {
    "provider": "github",
    "host": "github.com",
    "organization": "Interested-Deving-1896",
    "repository": "fork-sync-all",
    "subject_type": "pull_request",
    "operation": "update",
    "change_id": "PR-1",
    "base_revision": "base-sha",
    "revision": "head-sha",
}


def descriptor(gate_id="gate.one", **updates):
    item = {
        "gate_id": gate_id,
        "contract_version": "1.0.0",
        "owner": "test-owner",
        "category": "test",
        "required": True,
        "lifecycle": "active",
        "applicability": {},
        "dependencies": [],
    }
    item.update(updates)
    return item


def result(gate_id="gate.one", **updates):
    item = {
        "gate_id": gate_id,
        "contract_version": "1.0.0",
        "subject": dict(SUBJECT),
        "status": "pass",
        "evaluator_id": "fixture-evaluator",
        "evaluator_version": "1.0.0",
        "observed_at": NOW,
        "evidence": [{"kind": "fixture", "ref": "sha256:fixture"}],
    }
    item.update(updates)
    return item


def aggregate(descriptors, results, subject=None, **kwargs):
    return ENGINE.aggregate_gates(
        descriptors, results, subject or SUBJECT, now=NOW, **kwargs
    )


class GateEngineTests(unittest.TestCase):
    def test_exact_revision_pass_is_report_only(self):
        report = aggregate([descriptor()], [result()])
        self.assertEqual(report["status"], "pass")
        self.assertTrue(report["report_only"])
        self.assertEqual(report["authorization"], "not_evaluated")
        self.assertEqual(report["merge_permission"], "not_evaluated")
        self.assertEqual(report["execution_permission"], "not_evaluated")

    def test_pending_lifecycle_cannot_report_pass(self):
        pending = descriptor(lifecycle="pending")
        report = aggregate([pending], [result()])
        self.assertEqual(report["status"], "pending")
        self.assertEqual(report["gates"][0]["status"], "pending")
        self.assertIn("only active gates", report["gates"][0]["reason"])

    def test_missing_required_result_is_unknown(self):
        report = aggregate([descriptor()], [])
        self.assertEqual(report["status"], "unknown")
        self.assertEqual(report["gates"][0]["status"], "unknown")

    def test_revision_mismatch_fails_closed(self):
        wrong = result(subject={**SUBJECT, "revision": "different-head"})
        self.assertEqual(aggregate([descriptor()], [wrong])["status"], "unknown")

    def test_contract_version_mismatch_fails_closed(self):
        self.assertEqual(
            aggregate([descriptor()], [result(contract_version="2.0.0")])["status"],
            "unknown",
        )

    def test_boolean_freshness_windows_are_rejected(self):
        for value in (True, False):
            with self.subTest(value=value):
                with self.assertRaises(ENGINE.GateContractError):
                    aggregate([descriptor()], [result()], max_age_seconds=value)

    def test_non_negative_integer_freshness_windows_are_accepted(self):
        for value in (0, 1, 86400):
            with self.subTest(value=value):
                report = aggregate(
                    [descriptor()], [result()], max_age_seconds=value
                )
                self.assertEqual(report["status"], "pass")

    def test_stale_evidence_does_not_pass(self):
        old = result(observed_at="2026-12-20T00:00:00Z")
        self.assertEqual(
            aggregate([descriptor()], [old], max_age_seconds=60)["status"],
            "stale",
        )

    def test_future_evidence_does_not_pass(self):
        future = result(observed_at="2026-12-24T00:00:00Z")
        self.assertEqual(aggregate([descriptor()], [future])["status"], "unknown")

    def test_expired_evidence_is_stale(self):
        expired = result(
            observed_at="2026-12-23T16:00:00Z",
            expires_at="2026-12-23T16:59:00Z",
        )
        self.assertEqual(aggregate([descriptor()], [expired])["status"], "stale")

    def test_expiry_before_observation_is_unknown(self):
        invalid = result(expires_at="2026-12-23T16:00:00Z")
        self.assertEqual(aggregate([descriptor()], [invalid])["status"], "unknown")

    def test_required_skipped_is_blocked(self):
        self.assertEqual(
            aggregate([descriptor()], [result(status="skipped")])["status"],
            "blocked",
        )

    def test_required_advisory_is_blocked(self):
        self.assertEqual(
            aggregate([descriptor()], [result(status="advisory")])["status"],
            "blocked",
        )

    def test_pass_without_evidence_is_unknown(self):
        self.assertEqual(
            aggregate([descriptor()], [result(evidence=[])])["status"],
            "unknown",
        )

    def test_not_applicable_requires_explicit_selector(self):
        item = descriptor(applicability={"subject_types": ["merge_request"]})
        report = aggregate([item], [])
        self.assertEqual(report["status"], "pass")
        self.assertEqual(report["gates"][0]["status"], "not_applicable")

    def test_child_cannot_self_declare_not_applicable(self):
        self.assertEqual(
            aggregate([descriptor()], [result(status="not_applicable")])["status"],
            "unknown",
        )

    def test_dependency_is_evaluated_before_dependent(self):
        parent = descriptor("parent")
        child = descriptor("child", dependencies=["parent"])
        parent_result = result("parent", status="blocked")
        child_result = result("child")
        report = aggregate([child, parent], [child_result, parent_result])
        self.assertEqual(report["evaluation_order"], ["parent", "child"])
        self.assertEqual(report["gates"][1]["status"], "blocked")
        self.assertEqual(report["status"], "blocked")

    def test_missing_dependency_rejected(self):
        with self.assertRaises(ENGINE.GateContractError):
            aggregate([descriptor(dependencies=["missing"])], [])

    def test_dependency_cycle_rejected(self):
        a = descriptor("a", dependencies=["b"])
        b = descriptor("b", dependencies=["a"])
        with self.assertRaises(ENGINE.GateContractError):
            aggregate([a, b], [])

    def test_duplicate_gate_id_rejected(self):
        with self.assertRaises(ENGINE.GateContractError):
            aggregate([descriptor(), descriptor()], [])

    def test_duplicate_result_rejected(self):
        with self.assertRaises(ENGINE.GateContractError):
            aggregate([descriptor()], [result(), result()])

    def test_undeclared_result_rejected(self):
        with self.assertRaises(ENGINE.GateContractError):
            aggregate([descriptor()], [result("not-declared")])

    def test_subject_requires_exact_revision_identity(self):
        with self.assertRaises(ENGINE.GateContractError):
            aggregate([descriptor()], [result()], {"provider": "github"})

    def test_empty_gate_inventory_is_not_a_pass(self):
        with self.assertRaises(ENGINE.GateContractError):
            aggregate([], [])

    def test_missing_applicability_subject_field_is_unknown_not_not_applicable(self):
        item = descriptor(applicability={"subject_types": ["pull_request"]})
        subject = {key: value for key, value in SUBJECT.items() if key != "subject_type"}
        report = aggregate([item], [], subject)
        self.assertEqual(report["status"], "unknown")
        self.assertEqual(report["gates"][0]["status"], "unknown")

    def test_malformed_evidence_subject_is_unknown(self):
        malformed = result(subject={"provider": "github"})
        report = aggregate([descriptor()], [malformed])
        self.assertEqual(report["status"], "unknown")

    def test_unrecognized_unhashable_status_is_unknown(self):
        malformed = result(status={"pass": True})
        report = aggregate([descriptor()], [malformed])
        self.assertEqual(report["status"], "unknown")

    def test_pass_requires_a_list_of_evidence_references(self):
        malformed = result(evidence={"ref": "not-an-array"})
        report = aggregate([descriptor()], [malformed])
        self.assertEqual(report["status"], "unknown")

    def test_missing_evaluator_identity_is_unknown(self):
        malformed = result(evaluator_id="", evaluator_version="")
        self.assertEqual(aggregate([descriptor()], [malformed])["status"], "unknown")

    def test_child_evidence_and_provenance_are_preserved(self):
        child = result()
        report = aggregate([descriptor()], [child])
        gate = report["gates"][0]
        self.assertEqual(gate["evidence"], child["evidence"])
        self.assertEqual(gate["evaluator_id"], child["evaluator_id"])
        self.assertEqual(gate["evaluator_version"], child["evaluator_version"])

    def test_fail_has_precedence_over_blocked_and_unknown(self):
        descriptors = [descriptor("a"), descriptor("b"), descriptor("c")]
        results = [
            result("a", status="unknown"),
            result("b", status="blocked"),
            result("c", status="fail"),
        ]
        self.assertEqual(aggregate(descriptors, results)["status"], "fail")


if __name__ == "__main__":
    unittest.main()
