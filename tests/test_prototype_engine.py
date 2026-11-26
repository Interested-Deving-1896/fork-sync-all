"""Offline Prototype Engine proposal validation tests."""
import copy
import unittest
from scripts.prototype_engine import PrototypeError, build_prototype

def sample():
    return {"schema_version":"1.0","prototype_id":"proto.requirements-v1",
      "problem":"Trace requirements to evidence without duplicating authority.",
      "scope":"offline architecture proposal","fidelity":"schema-contract","risk":"moderate",
      "inputs":[{"reference":"#1157","revision":"issue-rev-1","digest":"sha256:"+"a"*64}],
      "assumptions":["#1011 remains the sole authorization gate."],
      "unknowns":["Canonical requirement ID namespace remains to be confirmed."],
      "unresolved_decisions":["Whether requirement status vocabulary will be shared."],
      "alternatives":[{"name":"standalone registry","rationale":"Rejected: duplicates existing source ownership."},
                      {"name":"traceability projection","rationale":"Preferred: consumes canonical sources."}],
      "components":[{"name":"validator","responsibility":"validate requirement sets"}],
      "contracts":[{"name":"requirement-set","version":"1.0"}],
      "threats":["Untrusted generated content must remain inert."],
      "data_flows":["Issues/specs -> requirements contract -> evidence report"],
      "failure_modes":["Stale evidence","Conflicting requirement sources"],
      "acceptance_criteria":["All accepted requirements have criteria or an explicit exception."],
      "fixture_needs":["duplicate-id","stale-evidence","conflict"],
      "migration_notes":["No existing issue records are modified."]}

class PrototypeEngineTests(unittest.TestCase):
    def test_deterministic_inert_proposal(self):
        a=build_prototype(sample()); b=build_prototype(copy.deepcopy(sample()))
        self.assertEqual(a,b); self.assertFalse(a["execution"]["provider_writes"])
        self.assertFalse(a["promotion"]["implementation_authorized"])
    def test_requires_pinned_inputs_and_explicit_unknowns(self):
        doc=sample(); doc["inputs"][0]["digest"]="latest"
        with self.assertRaises(PrototypeError): build_prototype(doc)
        doc=sample(); del doc["unknowns"]
        with self.assertRaises(PrototypeError): build_prototype(doc)
    def test_rejects_unreviewed_or_unsupported_fidelity(self):
        doc=sample(); doc["fidelity"]="production"
        with self.assertRaises(PrototypeError): build_prototype(doc)
    def test_requires_alternatives_and_acceptance(self):
        doc=sample(); doc["alternatives"]=[]
        with self.assertRaises(PrototypeError): build_prototype(doc)
        doc=sample(); doc["acceptance_criteria"]=[]
        with self.assertRaises(PrototypeError): build_prototype(doc)
    def test_rejects_malformed_shapes(self):
        for value in (None, [], "bad"):
            with self.assertRaises(PrototypeError): build_prototype(value)
        doc=sample(); doc["components"]={}
        with self.assertRaises(PrototypeError): build_prototype(doc)

if __name__ == "__main__": unittest.main()
