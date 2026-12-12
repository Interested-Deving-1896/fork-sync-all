#!/usr/bin/env python3
"""Offline tests for FSA endpoint and authorization engine slices."""
import importlib.util, json, pathlib, unittest
ROOT=pathlib.Path(__file__).resolve().parents[1]
def load(name,path):
 spec=importlib.util.spec_from_file_location(name,ROOT/path); mod=importlib.util.module_from_spec(spec); spec.loader.exec_module(mod); return mod
END=load("fsa_endpoints","fsa-api/core/engines/endpoints/normalize.py")
AUTH=load("fsa_auth","fsa-api/core/engines/authorization/evaluate.py")
EP={"endpoint_id":"workflow-read","version":"1.0.0","method":"GET","path":"/api/workflows/{name}","state":"active","exposure":"internal","auth":{"required":True,"policy_ref":"workflow-read-policy"}}
POL={"policy_id":"workflow-read-policy","version":"1.0.0","default_effect":"deny","rules":[{"effect":"allow","subject":"ci-bot","action":"workflow:read","resource":"repo/workflows","required_scopes":["workflow:read"],"required_roles":["reader"],"mfa_required":False,"approval_required":False}]}
REQ={"identity":{"authenticated":True,"assurance":"verified","principal":"ci-bot","scopes":["workflow:read"],"roles":["reader"],"mfa_verified":False},"action":"workflow:read","resource":"repo/workflows","approval_granted":False}
class EndpointTests(unittest.TestCase):
 def test_active_endpoint_requires_policy_and_dispatch_remains_disabled(self): self.assertFalse(END.validate_endpoint(EP)["dispatch_enabled"])
 def test_missing_auth_and_policy_rejected(self):
  with self.assertRaises(ValueError): END.validate_endpoint({**EP,"auth":{"required":False,"policy_ref":None}})
 def test_traversal_query_encoded_and_bad_parameter_rejected(self):
  for p in ("/api/../admin","/api/x?q=1","/api/%2fadmin","/api/{bad-name}"):
   with self.subTest(path=p),self.assertRaises(ValueError): END.validate_endpoint({**EP,"path":p})
 def test_unknown_fields_rejected(self):
  with self.assertRaises(ValueError): END.validate_endpoint({**EP,"handler":"exec"})
 def test_duplicate_descriptors_rejected(self):
  with self.assertRaises(ValueError): END.normalize_endpoint_catalog([EP,EP])
 def test_contract_schemas_parse_and_are_strict(self):
  for name in ("endpoint-catalog.schema.json","authorization-request.schema.json","authorization-decision.schema.json"):
   schema=json.loads((ROOT/"fsa-api/core/contracts"/name).read_text())
   self.assertFalse(schema.get("additionalProperties",True))
  endpoint_schema=json.loads((ROOT/"fsa-api/core/contracts/endpoint-catalog.schema.json").read_text())
  self.assertIn("allOf",endpoint_schema["$defs"]["endpoint"])

class AuthorizationTests(unittest.TestCase):
 def test_verified_explicit_allow(self): self.assertEqual(AUTH.evaluate_authorization(POL,REQ)["reason"],"explicit_allow")
 def test_default_deny(self): self.assertEqual(AUTH.evaluate_authorization({**POL,"rules":[]},REQ)["reason"],"default_deny")
 def test_deny_overrides_allow(self):
  d={"effect":"deny","subject":"ci-bot","action":"workflow:read","resource":"repo/workflows","required_scopes":[],"required_roles":[],"mfa_required":False,"approval_required":False}
  self.assertEqual(AUTH.evaluate_authorization({**POL,"rules":[POL["rules"][0],d]},REQ)["reason"],"explicit_deny")
 def test_unverified_identity_denied(self):
  q={**REQ,"identity":{**REQ["identity"],"assurance":"unverified"}}
  self.assertEqual(AUTH.evaluate_authorization(POL,q)["reason"],"identity_not_verified")
 def test_mfa_and_approval_requirements_fail_closed(self):
  r={**POL["rules"][0],"mfa_required":True,"approval_required":True}
  self.assertEqual(AUTH.evaluate_authorization({**POL,"rules":[r]},REQ)["reason"],"default_deny")
 def test_unknown_policy_rule_fields_rejected(self):
  with self.assertRaises(ValueError): AUTH.evaluate_authorization({**POL,"rules":[{**POL["rules"][0],"wildcard":True}]},REQ)
if __name__=="__main__": unittest.main()
