"""Offline regression tests for provider verification and mirror parity."""
import json
import sys
import unittest
from datetime import datetime,timezone
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"scripts"))
import provider_verification as pv

class ProviderVerificationTests(unittest.TestCase):
 def fixture(self,name):
  return json.loads((ROOT/"tests/fixtures/provider-verification"/(name+".json")).read_text())
 def request(self):
  x=self.fixture("github")
  x["identity"]={k:x[k] for k in ("provider","host","namespace","repository")}
  return x
 def now(self):
  return datetime(2026,12,16,12,5,tzinfo=timezone.utc)
 def test_github_identity_and_host_normalization(self):
  x=self.fixture("github"); x["host"]="HTTPS://GITHUB.COM/"
  identity=pv.normalize_identity(x)
  self.assertEqual(identity["host"],"https://github.com")
  self.assertEqual(identity["repository"]["id"],"repo-200")
 def test_gitlab_subgroup_identity(self):
  self.assertEqual(pv.normalize_identity(self.fixture("gitlab"))["namespace"]["kind"],"subgroup")
 def test_name_without_stable_id_rejected(self):
  x=self.fixture("github"); del x["repository"]["id"]
  with self.assertRaises(pv.ContractError): pv.normalize_identity(x)
 def test_http_and_embedded_credentials_rejected(self):
  x=self.fixture("github"); x["host"]="http://github.com"
  with self.assertRaises(pv.ContractError): pv.normalize_identity(x)
  x["host"]="https://user:pass@github.com"
  with self.assertRaises(pv.ContractError): pv.normalize_identity(x)
 def test_secret_fields_rejected(self):
  x=self.fixture("github"); x["access_token"]="never-store"
  with self.assertRaises(pv.ContractError): pv.normalize_identity(x)
 def test_conflicting_urls_for_same_stable_identity_ambiguous(self):
  a=self.fixture("github"); b=self.fixture("github")
  b["repository"]["canonical_url"]="https://github.com/other/fork-sync-all"
  self.assertEqual(len(pv.detect_identity_ambiguity([a,b])),1)
 def test_fresh_complete_evidence_verified(self):
  self.assertEqual(pv.evaluate_verification(self.request(),now=self.now())["status"],"verified")
 def test_partial_pagination_never_verified(self):
  x=self.request(); x["observation"]["pagination_complete"]=False
  self.assertEqual(pv.evaluate_verification(x,now=self.now())["status"],"partial")
 def test_missing_check_remains_verifying(self):
  x=self.request(); x["checks"].pop()
  self.assertEqual(pv.evaluate_verification(x,now=self.now())["status"],"verifying")
 def test_missing_evidence_reference_is_unknown(self):
  x=self.request(); x["checks"][0]["evidence_ref"]=""
  self.assertEqual(pv.evaluate_verification(x,now=self.now())["status"],"unknown")
 def test_failed_check_is_failed(self):
  x=self.request(); x["checks"][0]["result"]="fail"
  self.assertEqual(pv.evaluate_verification(x,now=self.now())["status"],"failed")
 def test_denied_permission_blocks(self):
  x=self.request(); x["observation"]["permission_state"]="denied"
  self.assertEqual(pv.evaluate_verification(x,now=self.now())["status"],"blocked")
 def test_stale_evidence_not_verified(self):
  self.assertEqual(pv.evaluate_verification(self.request(),now=datetime(2026,12,17,tzinfo=timezone.utc))["status"],"stale")
 def test_ambiguous_mapping_is_unknown(self):
  x=self.request(); x["identity_ambiguous"]=True
  self.assertEqual(pv.evaluate_verification(x,now=self.now())["status"],"unknown")
 def test_equal_required_refs_have_parity(self):
  s={"revision":"s1","coverage_complete":True,"pagination_complete":True,"refs":{"refs/heads/main":"abc"}}
  t={"revision":"t1","coverage_complete":True,"pagination_complete":True,"refs":{"refs/heads/main":"abc"}}
  r=pv.compare_mirror_parity(s,t,{"edge_id":"github-to-gitlab","required_refs":["refs/heads/main"]})
  self.assertEqual(r["status"],"parity"); self.assertFalse(r["remediation_authorized"])
 def test_sha_mismatch_is_finding_only(self):
  s={"coverage_complete":True,"pagination_complete":True,"refs":{"refs/heads/main":"abc"}}
  t={"coverage_complete":True,"pagination_complete":True,"refs":{"refs/heads/main":"xyz"}}
  r=pv.compare_mirror_parity(s,t,{"edge_id":"edge-1","required_refs":["refs/heads/main"]})
  self.assertEqual(r["status"],"mismatch"); self.assertFalse(r["remediation_authorized"])
 def test_incomplete_inventory_is_partial(self):
  s={"coverage_complete":False,"pagination_complete":True,"refs":{"refs/heads/main":"abc"}}
  t={"coverage_complete":True,"pagination_complete":True,"refs":{"refs/heads/main":"abc"}}
  self.assertEqual(pv.compare_mirror_parity(s,t,{"edge_id":"edge-1","required_refs":["refs/heads/main"]})["status"],"partial")
 def test_tag_comparison_is_opt_in(self):
  s={"coverage_complete":True,"pagination_complete":True,"refs":{"refs/heads/main":"abc"},"tags":{"v1":"a"}}
  t={"coverage_complete":True,"pagination_complete":True,"refs":{"refs/heads/main":"abc"},"tags":{"v1":"b"}}
  r=pv.compare_mirror_parity(s,t,{"edge_id":"edge-1","required_refs":["refs/heads/main"],"compare_tags":True})
  self.assertEqual(r["mismatches"][0]["ref"],"tag:v1")

if __name__=="__main__": unittest.main()
