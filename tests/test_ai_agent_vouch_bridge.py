from __future__ import annotations
import importlib.util, unittest
from pathlib import Path
P=Path(__file__).resolve().parents[1]/"scripts"/"ai-agent-vouch-bridge.py"
S=importlib.util.spec_from_file_location("ai_agent_vouch_bridge",P)
B=importlib.util.module_from_spec(S)
assert S and S.loader
S.loader.exec_module(B)
class Tests(unittest.TestCase):
 def args(self,**kw):
  d={"agent":"opencode","principal":"maintainer","repository":"Interested-Deving-1896/fork-sync-all","workflow":"opencode","run_id":"12345"}; d.update(kw); return type("Args",(),d)()
 def test_unverified_advisory_context(self):
  r=B.build_record(self.args()); self.assertEqual(r["status"],"context_unverified"); self.assertEqual(r["assessment"]["human_vouch"],"not_evaluated"); self.assertEqual(r["assessment"]["trust_tier"],"unchanged"); self.assertFalse(r["safety"]["operation_authorization"])
 def test_bad_repository(self):
  with self.assertRaises(ValueError): B.build_record(self.args(repository="bad"))
 def test_bad_run_id(self):
  with self.assertRaises(ValueError): B.build_record(self.args(run_id="secret"))
 def test_missing_sponsor(self):
  with self.assertRaises(ValueError): B.build_record(self.args(principal=""))
if __name__=="__main__": unittest.main()
