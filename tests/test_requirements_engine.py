"""Offline Requirements Engine contract and adversarial tests."""
import copy
import unittest
from scripts.requirements_engine import RequirementsError, export_requirements, validate_requirements

def sample():
    return {"schema_version":"1.0","source":{"kind":"issue","reference":"#1157","revision":"fixture-r1"},
      "requirements":[
        {"id":"req.core.identity","statement":"Every requirement has stable identity.","kind":"functional","priority":"high","owner":"requirements-engine","status":"accepted","acceptance_criteria":["ID is stable and unique"],"dependencies":[],"conflicts":[],"design_refs":["arch://requirements-v1"],"contract_refs":["schema://requirements-v1"],"implementation_refs":[],"test_refs":["test://identity"],"evidence_refs":[]},
        {"id":"req.core.evidence","statement":"Verified claims cite evidence.","kind":"quality","priority":"high","owner":"requirements-engine","status":"verified","acceptance_criteria":["Evidence is revision-pinned"],"verification":{"method":"offline-test","evidence_refs":["fixture://evidence/1"]}}]}

class RequirementsEngineTests(unittest.TestCase):
    def test_validates_and_exports_stably(self):
        doc=sample()
        first=export_requirements(doc); second=export_requirements(copy.deepcopy(doc))
        self.assertEqual(first,second)
        self.assertTrue(first["content_digest"].startswith("sha256:"))
        self.assertFalse(first["execution"]["provider_writes"])
    def test_rejects_bad_top_level_and_malformed_members(self):
        for value in (None, [], "bad"):
            with self.assertRaises(RequirementsError): validate_requirements(value)
        doc=sample(); doc["requirements"][0]["dependencies"]=[{}]
        with self.assertRaises(RequirementsError): validate_requirements(doc)
    def test_rejects_duplicate_ids_and_unknown_refs(self):
        doc=sample(); doc["requirements"].append(copy.deepcopy(doc["requirements"][0]))
        with self.assertRaises(RequirementsError): validate_requirements(doc)
        doc=sample(); doc["requirements"][0]["dependencies"]=["missing"]
        with self.assertRaises(RequirementsError): validate_requirements(doc)
    def test_dependency_cycles_are_rejected(self):
        doc=sample()
        doc["requirements"][0]["dependencies"]=["req.core.evidence"]
        doc["requirements"][1]["dependencies"]=["req.core.identity"]
        with self.assertRaisesRegex(RequirementsError, "dependency cycle"):
            validate_requirements(doc)
    def test_verified_requires_evidence(self):
        doc=sample(); doc["requirements"][1]["verification"]["evidence_refs"]=[]
        with self.assertRaises(RequirementsError): validate_requirements(doc)
    def test_conflicts_must_be_reciprocal(self):
        doc=sample(); doc["requirements"][0]["conflicts"]=["req.core.evidence"]
        with self.assertRaises(RequirementsError): validate_requirements(doc)

if __name__ == "__main__": unittest.main()
