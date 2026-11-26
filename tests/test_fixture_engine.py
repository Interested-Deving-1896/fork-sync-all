"""Offline Fixture Engine tests, including malformed and adversarial data."""
import copy
import unittest
from scripts.fixture_engine import FixtureError, digest, generate_variant, select_fixtures, validate_manifest

def sample():
    return {"schema_version":"1.0","generator_version":"1.0.0","fixtures":[
      {"id":"provider.repo","kind":"repository-observation","synthetic":True,
       "provenance":{"source":"fixture://fsa","revision":"r1"},"dependencies":[],
       "payload":{"provider":"synthetic","repository_id":"fixture:repo-1"}},
      {"id":"workflow.failed","kind":"workflow-response","synthetic":True,
       "provenance":{"source":"fixture://fsa","revision":"r1"},"dependencies":["provider.repo"],
       "payload":{"conclusion":"failure","attempt":2}}]}

class FixtureEngineTests(unittest.TestCase):
    def test_selection_closes_dependencies_and_is_deterministic(self):
        doc=sample()
        a=select_fixtures(doc,["workflow.failed"]); b=select_fixtures(copy.deepcopy(doc),["workflow.failed"])
        self.assertEqual(a,b); self.assertEqual([x["id"] for x in a["fixtures"]],["provider.repo","workflow.failed"])
        self.assertFalse(a["execution"]["provider_writes"])
    def test_digest_is_canonical(self):
        self.assertEqual(digest({"b":2,"a":1}),digest({"a":1,"b":2}))
    def test_seeded_variants_repeat(self):
        fixture=sample()["fixtures"][0]
        self.assertEqual(generate_variant(fixture,42),generate_variant(fixture,42))
        self.assertNotEqual(generate_variant(fixture,42),generate_variant(fixture,43))
    def test_rejects_bad_shapes_unknown_deps_and_cycles(self):
        for value in (None, [], "bad"):
            with self.assertRaises(FixtureError): validate_manifest(value)
        doc=sample(); doc["fixtures"][0]["dependencies"]=[{}]
        with self.assertRaises(FixtureError): validate_manifest(doc)
        doc=sample(); doc["fixtures"][0]["dependencies"]=["missing"]
        with self.assertRaises(FixtureError): validate_manifest(doc)
        doc=sample(); doc["fixtures"][0]["dependencies"]=["workflow.failed"]
        with self.assertRaises(FixtureError): validate_manifest(doc)
    def test_rejects_credentials_and_live_fixture_identity(self):
        doc=sample(); doc["fixtures"][0]["payload"]["access_token"]="not-a-real-token"
        with self.assertRaises(FixtureError): validate_manifest(doc)
        doc=sample(); doc["fixtures"][0]["synthetic"]=False
        with self.assertRaises(FixtureError): validate_manifest(doc)
    def test_rejects_duplicate_ids(self):
        doc=sample(); doc["fixtures"].append(copy.deepcopy(doc["fixtures"][0]))
        with self.assertRaises(FixtureError): validate_manifest(doc)

if __name__ == "__main__": unittest.main()
