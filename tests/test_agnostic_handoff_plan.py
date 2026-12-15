import unittest
import uuid
from scripts.agnostic_handoff_plan import PlanError, build_plan

class FsaHandoffPlanTests(unittest.TestCase):
    def setUp(self):
        self.envelope={"schema_id":"org.openos.agnostic-handoff","schema_version":"1.0.0",
          "handoff_id":str(uuid.uuid4()),"direction":"push",
          "sender":{"system":"UAAPI","engine":"producer"},
          "recipient":{"system":"BDFS","engine":"quarantine"},
          "artifact":{"name":"fixture.bin","size_bytes":10,"sha256":"a"*64,"locator":"fixture://one"},
          "provenance":{"source_revision":"abc","created_by":"test"},
          "authorization":{"decision":"approved","policy_ref":"policy","approval_ref":"approval"},
          "state":"pending","created_at":"2026-12-09T00:00:00Z"}
    def test_plan_is_dry_run_and_gate_is_unresolved(self):
        plan=build_plan(self.envelope,"BDFS/quarantine")
        self.assertFalse(plan["execution"]["writes_performed"])
        self.assertTrue(plan["execution"]["requires_independent_gate_1011"])
        self.assertEqual(plan["authorization"]["global_gate_1011"],"not_resolved")
    def test_allowlist_mismatch_rejected(self):
        with self.assertRaises(PlanError): build_plan(self.envelope,"KPort/package")
    def test_denied_decision_rejected(self):
        self.envelope["authorization"]["decision"]="denied"
        with self.assertRaises(PlanError): build_plan(self.envelope,"BDFS/quarantine")
    def test_digest_required(self):
        del self.envelope["artifact"]["sha256"]
        with self.assertRaises(PlanError): build_plan(self.envelope,"BDFS/quarantine")
    def test_deterministic_idempotency_key(self):
        a=build_plan(self.envelope,"BDFS/quarantine")
        b=build_plan(self.envelope,"BDFS/quarantine")
        self.assertEqual(a["idempotency_key"],b["idempotency_key"])

if __name__=="__main__": unittest.main()
