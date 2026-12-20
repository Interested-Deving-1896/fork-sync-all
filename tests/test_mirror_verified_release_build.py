import importlib.util
import unittest
from pathlib import Path

SCRIPT = Path(__file__).parents[1] / "scripts" / "mirror_verified_release_build.py"
SPEC = importlib.util.spec_from_file_location("release_gate", SCRIPT)
gate = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(gate)
REV, DIGEST = "a" * 40, "b" * 64
POLICY = {"required_full_pipeline_group":"full-chain-flush","required_mirror_destinations":["OSP","OOC","GitLab"],"package":{"namespace":"Meta Mirror BDFS Blended Namespace"}}

def evidence():
    return {"schema_version":1,"engine_id":"agnostic-mirror-verified-release-build","source_revision":REV,
      "assembly":{"status":"verified","group_id":"full-chain-flush","source_revision":REV,"assembly_sha256":DIGEST},
      "mirror":{"status":"success","source_revision":REV,"run_id":"mirror-1","destinations":[{"id":x,"status":"success","revision":REV} for x in ("OSP","OOC","GitLab")]},
      "rust_build":{"status":"success","source_revision":REV,"build_profile":"release","target":"x86_64-unknown-linux-gnu","rustc_version":"1.xx","cargo_lock_sha256":DIGEST,"artifact_sha256":DIGEST},
      "trust":{"status":"verified","verifier_id":"trusted-ci","statement_sha256":DIGEST}}

class ReleaseGateTests(unittest.TestCase):
    def test_complete_evidence_eligible(self):
        e=evidence(); b=gate.validate(e,POLICY); self.assertEqual([],b)
        m=gate.build_manifest(e,b,POLICY); self.assertEqual("eligible",m["status"])
        self.assertFalse(m["publication"]["published"])
    def test_assembly_must_be_verified(self):
        e=evidence(); e["assembly"]["status"]="failed"; self.assertTrue(gate.validate(e,POLICY))
    def test_full_pipeline_group_required(self):
        e=evidence(); e["assembly"]["group_id"]="partial"; self.assertTrue(gate.validate(e,POLICY))
    def test_every_mirror_destination_required(self):
        e=evidence(); e["mirror"]["destinations"].pop(); self.assertTrue(gate.validate(e,POLICY))
    def test_mirror_revision_must_match(self):
        e=evidence(); e["mirror"]["destinations"][0]["revision"]="c"*40; self.assertTrue(gate.validate(e,POLICY))
    def test_rust_build_revision_must_match(self):
        e=evidence(); e["rust_build"]["source_revision"]="c"*40; self.assertTrue(gate.validate(e,POLICY))
    def test_rust_artifact_digest_required(self):
        e=evidence(); e["rust_build"]["artifact_sha256"]="invalid"; self.assertTrue(gate.validate(e,POLICY))
    def test_trusted_verification_required(self):
        e=evidence(); e["trust"]["status"]="unverified"; self.assertTrue(gate.validate(e,POLICY))
    def test_incomplete_evidence_fails_closed(self):
        self.assertTrue(gate.validate({},POLICY))
    def test_package_identity_is_deterministic(self):
        e=evidence(); self.assertEqual(gate.build_manifest(e,[],POLICY)["package_id"],gate.build_manifest(e,[],POLICY)["package_id"])

if __name__ == "__main__":
    unittest.main()
