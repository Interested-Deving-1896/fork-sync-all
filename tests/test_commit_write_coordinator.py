import unittest
from dataclasses import replace
from scripts.commit_write_coordinator import (
    AuthorizationDenied, CommitReceipt, CommitWritePlan, PlanError,
    PreconditionFailed, PostconditionFailed, execute
)

PARENT = "a" * 40
TREE = "b" * 40
NEW = "c" * 40

def plan():
    return CommitWritePlan.from_dict({
        "schema_version":"1.0", "provider":"github", "host":"github.com",
        "repository":"owner/repo", "branch":"feature/safe-write",
        "expected_parent_sha":PARENT, "tree_sha":TREE, "message":"test: guarded commit",
        "mutation_class":"git.commit_and_update_ref", "operation_id":"op-12345678",
        "idempotency_key":"idem-12345678", "created_at":"2026-11-24T12:00:00Z"
    })

class Gate:
    def __init__(self, allow=True): self.allow=allow; self.calls=0; self.seen=None
    def authorize_and_consume(self, decision, operation, digest):
        self.calls += 1; self.seen=(decision, operation, digest)
        return self.allow

class StrictGate(Gate):
    def __init__(self):
        super().__init__(True)
        self.used=set()
    def authorize_and_consume(self, decision, operation, digest):
        self.calls += 1
        if not isinstance(decision, dict) or decision.get("plan_digest") != digest:
            return False
        if decision.get("expires_at", "") <= "2026-11-24T00:00:00Z":
            return False
        token=decision.get("decision_id")
        if not token or token in self.used:
            return False
        self.used.add(token)
        return True

class Provider:
    def __init__(self, head=PARENT, receipt=None):
        self.head=head
        self.receipt=receipt or CommitReceipt(NEW,TREE,PARENT,"feature/safe-write")
        self.apply_calls=0
    def get_branch_head(self, repository, branch): return self.head
    def apply_commit(self, operation):
        self.apply_calls += 1
        self.head=self.receipt.commit_sha
        return self.receipt
    def get_commit(self, repository, commit_sha): return self.receipt
    def get_branch_head_after_write(self, repository, branch): return self.head

class CommitWriteCoordinatorTests(unittest.TestCase):
    def test_dry_run_is_default_and_never_touches_provider_or_gate(self):
        p=plan(); provider=Provider(); gate=Gate()
        result=execute(p, provider=provider, gate=gate, decision={"id":"x"})
        self.assertEqual(result["state"],"planned")
        self.assertFalse(result["mutated"])
        self.assertEqual(provider.apply_calls,0); self.assertEqual(gate.calls,0)

    def test_plan_digest_is_deterministic_and_changes_when_tampered(self):
        p=plan()
        self.assertEqual(p.digest(),p.digest())
        self.assertNotEqual(p.digest(),replace(p,message="changed").digest())

    def test_strict_plan_rejects_unknown_fields(self):
        value={k:getattr(plan(),k) for k in plan().__dataclass_fields__}
        value["force"]=True
        with self.assertRaises(PlanError): CommitWritePlan.from_dict(value)

    def test_invalid_sha_is_rejected(self):
        value={k:getattr(plan(),k) for k in plan().__dataclass_fields__}
        value["tree_sha"]="bad"
        with self.assertRaises(PlanError): CommitWritePlan.from_dict(value)

    def test_missing_gate_provider_or_decision_denies(self):
        with self.assertRaises(AuthorizationDenied):
            execute(plan(),dry_run=False,decision={"id":"x"},provider=Provider())

    def test_gate_denial_never_calls_writer(self):
        provider=Provider(); gate=Gate(False)
        with self.assertRaises(AuthorizationDenied):
            execute(plan(),dry_run=False,decision={"id":"x"},gate=gate,provider=provider)
        self.assertEqual(provider.apply_calls,0)

    def test_stale_preflight_never_calls_gate_or_writer(self):
        provider=Provider(head="d"*40); gate=Gate()
        with self.assertRaises(PreconditionFailed):
            execute(plan(),dry_run=False,decision={"id":"x"},gate=gate,provider=provider)
        self.assertEqual(gate.calls,0); self.assertEqual(provider.apply_calls,0)

    def test_authorized_write_is_read_back_verified(self):
        provider=Provider(); gate=Gate()
        result=execute(plan(),dry_run=False,decision={"id":"one-time"},gate=gate,provider=provider)
        self.assertEqual(result["state"],"verified")
        self.assertTrue(result["mutated"])
        self.assertEqual(gate.seen[2],plan().digest())
        self.assertEqual(provider.apply_calls,1)

    def test_expired_gate_decision_is_denied(self):
        p=plan(); gate=StrictGate(); provider=Provider()
        decision={"decision_id":"expired-123","plan_digest":p.digest(),"expires_at":"2026-11-23T23:59:59Z"}
        with self.assertRaises(AuthorizationDenied):
            execute(p,dry_run=False,decision=decision,gate=gate,provider=provider)
        self.assertEqual(provider.apply_calls,0)

    def test_replayed_gate_decision_is_denied(self):
        p=plan(); gate=StrictGate(); provider=Provider()
        decision={"decision_id":"once-only-123","plan_digest":p.digest(),"expires_at":"2026-11-25T00:00:00Z"}
        self.assertEqual(execute(p,dry_run=False,decision=decision,gate=gate,provider=provider)["state"],"verified")
        provider2=Provider()
        with self.assertRaises(AuthorizationDenied):
            execute(p,dry_run=False,decision=decision,gate=gate,provider=provider2)
        self.assertEqual(provider2.apply_calls,0)

    def test_tampered_plan_does_not_match_gate_decision(self):
        p=plan(); gate=StrictGate(); provider=Provider()
        decision={"decision_id":"bound-123456","plan_digest":p.digest(),"expires_at":"2026-11-25T00:00:00Z"}
        changed=replace(p,message="tampered")
        with self.assertRaises(AuthorizationDenied):
            execute(changed,dry_run=False,decision=decision,gate=gate,provider=provider)
        self.assertEqual(provider.apply_calls,0)

    def test_branch_change_after_authorization_blocks_write(self):
        class RacingProvider(Provider):
            def __init__(self): super().__init__(); self.reads=0
            def get_branch_head(self, repository, branch):
                self.reads += 1
                return PARENT if self.reads == 1 else "d"*40
        provider=RacingProvider(); gate=Gate()
        with self.assertRaises(PreconditionFailed):
            execute(plan(),dry_run=False,decision={"id":"x"},gate=gate,provider=provider)
        self.assertEqual(provider.apply_calls,0)

    def test_receipt_mismatch_is_not_verified(self):
        provider=Provider(receipt=CommitReceipt(NEW,"d"*40,PARENT,"feature/safe-write"))
        with self.assertRaises(PostconditionFailed):
            execute(plan(),dry_run=False,decision={"id":"x"},gate=Gate(),provider=provider)

    def test_readback_ref_mismatch_is_not_verified(self):
        class BadReadback(Provider):
            def get_branch_head_after_write(self, repository, branch): return PARENT
        with self.assertRaises(PostconditionFailed):
            execute(plan(),dry_run=False,decision={"id":"x"},gate=Gate(),provider=BadReadback())

if __name__ == "__main__":
    unittest.main()
