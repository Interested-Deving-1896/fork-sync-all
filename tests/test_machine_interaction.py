import unittest

from fsa.machine_interaction import (
    AuthorizationReceipt, CapabilityDeclaration, DiagnosticFinding, Evidence, MachineIdentity,
    MachineReadResult, MachineSnapshot, OfflineFakeWriter, OperationPlan,
    audit_snapshot, build_resolution_plan, digest, execute_authorized, verify_readback,
)


class MachineInteractionTests(unittest.TestCase):
    def setUp(self):
        self.identity = MachineIdentity("fixture", "machine-01", "vm")
        self.observed = Evidence(
            "ev-1", "observed", "2026-12-06T10:00:00Z", "fixture://snapshot",
            self.identity.fingerprint, {"power": "on", "agent": "ready"},
        )

    def plan(self, mutation_class="machine.config.write"):
        return OperationPlan.build(
            operation_id="op-1", identity=self.identity, source_revision="rev-a",
            operation="set-config", mutation_class=mutation_class,
            inputs={"setting": "mode", "value": "safe"},
            preconditions={"revision": "rev-a", "mode": "old"},
        )

    def receipt(self, plan):
        return AuthorizationReceipt(
            "#1011", "decision://fixture/1", plan.operation_id, plan.plan_digest,
            plan.machine_fingerprint, plan.mutation_class, "2026-12-06T11:00:00Z",
        )

    def test_audit_reports_unknown_and_incomplete_coverage(self):
        snapshot = MachineSnapshot(
            self.identity, "2026-12-06T10:00:00Z", "rev-a",
            (CapabilityDeclaration("machine.read", "supported", "ev-1"),
             CapabilityDeclaration("machine.session", "unknown")),
            (self.observed,),
        )
        report = audit_snapshot(snapshot)
        self.assertFalse(report.coverage_complete)
        self.assertEqual(report.unknown_capabilities, ("machine.session",))

    def test_evidence_for_another_machine_is_rejected(self):
        other = MachineIdentity("fixture", "machine-02", "vm")
        evidence = Evidence("ev-x", "observed", "2026-12-06T10:00:00Z",
                            "fixture://x", other.fingerprint, {})
        with self.assertRaises(ValueError):
            MachineSnapshot(self.identity, "2026-12-06T10:00:00Z", "rev-a", (), (evidence,))

    def test_duplicate_capabilities_and_evidence_are_rejected(self):
        cap = CapabilityDeclaration("machine.read", "supported", "ev-1")
        with self.assertRaises(ValueError):
            MachineSnapshot(self.identity, "2026-12-06T10:00:00Z", "rev-a", (cap, cap), ())
        with self.assertRaises(ValueError):
            MachineSnapshot(self.identity, "2026-12-06T10:00:00Z", "rev-a", (), (self.observed, self.observed))

    def test_plan_digest_is_deterministic_and_binds_target_and_inputs(self):
        first = self.plan()
        second = self.plan()
        self.assertEqual(first.plan_digest, second.plan_digest)
        changed = OperationPlan.build(
            operation_id="op-1", identity=MachineIdentity("fixture", "other", "vm"),
            source_revision="rev-a", operation="set-config",
            mutation_class="machine.config.write",
            inputs={"setting": "mode", "value": "safe"},
            preconditions={"revision": "rev-a", "mode": "old"},
        )
        self.assertNotEqual(first.plan_digest, changed.plan_digest)

    def test_write_requires_exact_global_gate_receipt_and_verifier(self):
        plan = self.plan()
        writer = OfflineFakeWriter()
        receipt = self.receipt(plan)
        result = execute_authorized(
            plan, receipt, now="2026-12-06T10:30:00Z",
            verify_with_global_gate=lambda r, p: True, writer=writer,
        )
        self.assertEqual(result["execution"], "offline_fake")
        self.assertEqual(writer.calls, [plan.plan_digest])

    def test_denied_or_unverifiable_authorization_never_calls_writer(self):
        plan = self.plan()
        writer = OfflineFakeWriter()
        with self.assertRaises(PermissionError):
            execute_authorized(
                plan, self.receipt(plan), now="2026-12-06T10:30:00Z",
                verify_with_global_gate=lambda r, p: False, writer=writer,
            )
        self.assertEqual(writer.calls, [])

    def test_plan_or_target_drift_rejects_receipt(self):
        plan = self.plan()
        changed = OperationPlan.build(
            operation_id="op-1", identity=self.identity, source_revision="rev-a",
            operation="set-config", mutation_class="machine.config.write",
            inputs={"setting": "mode", "value": "unsafe"},
            preconditions={"revision": "rev-a", "mode": "old"},
        )
        writer = OfflineFakeWriter()
        with self.assertRaises(ValueError):
            execute_authorized(
                changed, self.receipt(plan), now="2026-12-06T10:30:00Z",
                verify_with_global_gate=lambda r, p: True, writer=writer,
            )
        self.assertEqual(writer.calls, [])

    def test_expired_receipt_rejected(self):
        plan = self.plan()
        writer = OfflineFakeWriter()
        with self.assertRaises(ValueError):
            execute_authorized(
                plan, self.receipt(plan), now="2026-12-06T12:00:00Z",
                verify_with_global_gate=lambda r, p: True, writer=writer,
            )
        self.assertEqual(writer.calls, [])

    def test_read_class_cannot_use_writer(self):
        plan = self.plan("read")
        writer = OfflineFakeWriter()
        with self.assertRaises(ValueError):
            execute_authorized(
                plan, self.receipt(plan), now="2026-12-06T10:30:00Z",
                verify_with_global_gate=lambda r, p: True, writer=writer,
            )
        self.assertEqual(writer.calls, [])

    def test_verification_uses_readback_not_writer_response(self):
        readback = MachineReadResult(
            self.identity.fingerprint, "rev-b", (self.observed,)
        )
        result = verify_readback(
            identity=self.identity, source_revision="rev-b",
            expected={"power": "on", "agent": "ready"}, readback=readback,
        )
        self.assertEqual(result.status, "verified")
        self.assertEqual(result.matched, ("agent", "power"))

    def test_missing_or_non_observed_evidence_is_inconclusive(self):
        stale = Evidence("ev-stale", "stale", "2026-12-06T10:00:00Z",
                         "fixture://stale", self.identity.fingerprint, {"power": "on"})
        readback = MachineReadResult(self.identity.fingerprint, "rev-b", (stale,))
        result = verify_readback(
            identity=self.identity, source_revision="rev-b",
            expected={"power": "on"}, readback=readback,
        )
        self.assertEqual(result.status, "inconclusive")
        self.assertIn("ev-stale", result.unavailable)

    def test_mismatch_fails_verification(self):
        wrong = Evidence("ev-wrong", "observed", "2026-12-06T10:00:00Z",
                         "fixture://wrong", self.identity.fingerprint, {"power": "off"})
        readback = MachineReadResult(self.identity.fingerprint, "rev-b", (wrong,))
        result = verify_readback(
            identity=self.identity, source_revision="rev-b",
            expected={"power": "on"}, readback=readback,
        )
        self.assertEqual(result.status, "failed")
        self.assertEqual(result.mismatched, ("power",))

    def test_wrong_machine_or_revision_readback_is_rejected(self):
        readback = MachineReadResult(self.identity.fingerprint, "rev-old", (self.observed,))
        with self.assertRaises(ValueError):
            verify_readback(identity=self.identity, source_revision="rev-b",
                            expected={"power": "on"}, readback=readback)

    def test_canonical_digest_is_order_independent_for_mappings(self):
        self.assertEqual(digest({"a": 1, "b": 2}), digest({"b": 2, "a": 1}))


    def test_resolver_emits_plan_only_and_delegates_repair(self):
        finding = DiagnosticFinding(
            "finding-1", "configuration", "medium", "high", "hypothesis",
            "Declared configuration differs from observed state", ("ev-1",),
        )
        plan = build_resolution_plan(
            (finding,), ("propose configuration correction",),
            delegated_owner="#1280",
        )
        self.assertEqual(plan.execution, "none")
        self.assertEqual(plan.authorization, "not_evaluated")
        self.assertEqual(plan.delegated_owner, "#1280")

    def test_resolver_requires_evidence_and_actions(self):
        with self.assertRaises(ValueError):
            DiagnosticFinding("finding-2", "health", "high", "high", "confirmed", "No evidence", ())
        finding = DiagnosticFinding(
            "finding-3", "health", "low", "unknown", "unknown", "Unknown state", ("ev-1",),
        )
        with self.assertRaises(ValueError):
            build_resolution_plan((finding,), (), delegated_owner="#1280")


    def test_contradictory_readback_facts_fail_verification(self):
        first = Evidence("ev-on", "observed", "2026-12-06T10:00:00Z",
                         "fixture://on", self.identity.fingerprint, {"power": "on"})
        second = Evidence("ev-off", "observed", "2026-12-06T10:01:00Z",
                          "fixture://off", self.identity.fingerprint, {"power": "off"})
        readback = MachineReadResult(self.identity.fingerprint, "rev-b", (first, second))
        result = verify_readback(
            identity=self.identity, source_revision="rev-b",
            expected={"power": "on"}, readback=readback,
        )
        self.assertEqual(result.status, "failed")
        self.assertEqual(result.mismatched, ("power",))


if __name__ == "__main__":
    unittest.main()
