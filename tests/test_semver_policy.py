import importlib.util
import pathlib
import sys
import unittest

ROOT=pathlib.Path(__file__).resolve().parents[1]
SPEC=importlib.util.spec_from_file_location("fsa_semver_policy",ROOT/"scripts"/"semver_policy.py")
POLICY=importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name]=POLICY
SPEC.loader.exec_module(POLICY)

class SemVerPolicyTests(unittest.TestCase):
    def test_valid_tag_requires_explicit_prefix_and_never_authorizes(self):
        r=POLICY.evaluate({"schema_version":1,"context":"tag","version":"v1.2.3","tag_prefix":"v"})
        self.assertEqual(r["decision"],"version_valid")
        self.assertEqual(r["normalized_version"],"1.2.3")
        self.assertEqual(r["authorization"],"not_evaluated")
        self.assertEqual(r["artifact_integrity"],"not_evaluated")
    def test_constraint_match_is_not_authorization(self):
        r=POLICY.evaluate({"schema_version":1,"context":"ota","version":"1.5.0","constraint":"^1.0.0"})
        self.assertEqual(r["decision"],"constraint_match")
        self.assertEqual(r["constraint_result"],"match")
        self.assertEqual(r["authorization"],"not_evaluated")
    def test_constraint_mismatch_is_separate(self):
        r=POLICY.evaluate({"schema_version":1,"context":"release","version":"2.0.0","constraint":"<2.0.0"})
        self.assertEqual(r["decision"],"constraint_mismatch")
        self.assertEqual(r["authorization"],"not_evaluated")
    def test_prefix_is_never_implicit(self):
        with self.assertRaises(POLICY.SEMVER.SemVerError):
            POLICY.evaluate({"schema_version":1,"context":"tag","version":"v1.2.3"})
    def test_prefix_is_context_bound_and_exact(self):
        requests=[
          {"schema_version":1,"context":"release","version":"v1.2.3","tag_prefix":"v"},
          {"schema_version":1,"context":"tag","version":"x1.2.3","tag_prefix":"v"},
          {"schema_version":1,"context":"unknown","version":"1.2.3"}]
        for request in requests:
            with self.subTest(request=request), self.assertRaises(POLICY.SEMVER.SemVerError):
                POLICY.evaluate(request)
    def test_embedded_and_vendor_uaapi_copies_match(self):
        a=ROOT/"fsa-api"/"uaa"/"lib"/"semver.py"
        b=ROOT/"vendor"/"unified-agnostic-api"/"lib"/"semver.py"
        self.assertEqual(a.read_bytes(),b.read_bytes())

if __name__=="__main__": unittest.main()
