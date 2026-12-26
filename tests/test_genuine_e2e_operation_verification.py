from __future__ import annotations
import importlib.util, unittest
from pathlib import Path
P=Path(__file__).resolve().parents[1]/"scripts"/"genuine-e2e-operation-verification.py"
S=importlib.util.spec_from_file_location("genuine_e2e",P); M=importlib.util.module_from_spec(S); assert S and S.loader; S.loader.exec_module(M)
def envelope():
 return {"operation_id":"op-123","repository":"owner/repo","operation":"publish-release","requested_by":"maintainer","authorization_decision_id":"decision-1","execution_id":"run-123","status":"completed","dry_run":False,"started_at":"2026-12-12T10:00:00Z","completed_at":"2026-12-12T10:02:00Z","authorization":{"authority":"FSA-1011","decision":"allow","operation_id":"op-123","decision_id":"decision-1"},"stage_results":{s:{"status":"success","evidence_ref":"evidence:"+s} for s in M.REQUIRED_STAGES},"artifact_digests":[{"name":"receipt.json","sha256":"a"*64}],"trusted_verifier_attestation":{"status":"verified","verifier_id":"trusted-verifier","attestation_ref":"attestation:123","operation_id":"op-123"}}
class Tests(unittest.TestCase):
 def test_complete_operation_verifies(self):
  r=M.evaluate(envelope()); self.assertEqual(r["status"],"verified"); self.assertTrue(r["verified_record_issued"])
 def test_dry_run_never_verifies(self):
  d=envelope(); d["dry_run"]=True; self.assertEqual(M.evaluate(d)["status"],"not_verified")
 def test_partial_stage_never_verifies(self):
  d=envelope(); d["stage_results"]["execution"]["status"]="skipped"; self.assertEqual(M.evaluate(d)["status"],"not_verified")
 def test_authorization_must_be_operation_bound(self):
  d=envelope(); d["authorization"]["operation_id"]="other"; self.assertIn("operation_bound_1011_authorization_missing",M.evaluate(d)["failures"])
 def test_attestation_must_be_bound(self):
  d=envelope(); d["trusted_verifier_attestation"]["operation_id"]="other"; self.assertEqual(M.evaluate(d)["status"],"not_verified")
 def test_invalid_digest_never_verifies(self):
  d=envelope(); d["artifact_digests"][0]["sha256"]="bad"; self.assertEqual(M.evaluate(d)["status"],"not_verified")
 def test_invalid_time_order_never_verifies(self):
  d=envelope(); d["completed_at"]="2026-12-12T09:00:00Z"; self.assertEqual(M.evaluate(d)["status"],"not_verified")
if __name__=="__main__": unittest.main()
