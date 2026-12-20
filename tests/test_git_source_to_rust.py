import importlib.util
import unittest
from pathlib import Path
SCRIPT = Path(__file__).parents[1] / "scripts" / "git_source_to_rust.py"
SPEC = importlib.util.spec_from_file_location("git_source_to_rust", SCRIPT)
gate = importlib.util.module_from_spec(SPEC); SPEC.loader.exec_module(gate)
REV, DIGEST = "a" * 40, "b" * 64
PHASES = {name: "success" for name in gate.REQUIRED_PHASES}
def evidence():
    return {
      "schema_version": 1, "engine_id": "git-source-to-rust",
      "git_repository_release": {"format":"fsa-git-repository-release-v1","status":"eligible","release_id":DIGEST,
        "repository":{"provider":"github","owner":"example","name":"repo","canonical_url":"https://github.com/example/repo"},
        "source_revision":REV,"source_bundle_sha256":DIGEST},
      "full_pipeline_flush":{"workflow_name":"Full Chain Flush","run_id":"12345","run_attempt":"1","conclusion":"success","execution_mode":"live",
        "source_revision":REV,"repository":{"provider":"github","canonical_url":"https://github.com/example/repo"},"phase_inventory_complete":True,"phase_results":dict(PHASES)},
      "rust_build":{"status":"success","adapter_id":"example-rust-adapter","source_revision":REV,"toolchain":"stable",
        "target":"x86_64-unknown-linux-gnu","cargo_lock_sha256":DIGEST,"artifact_sha256":DIGEST,"locked":True,"network_disabled":True},
      "trust":{"status":"verified","verifier_id":"trusted-verifier","statement_sha256":DIGEST}}
POLICY={"package_format":"fsa-rust-git-source-v1"}
class GitSourceToRustTests(unittest.TestCase):
    def test_complete_flushed_source_is_eligible(self):
        e=evidence(); self.assertEqual([],gate.validate(e,POLICY))
        m=gate.build_manifest(e,[],POLICY); self.assertEqual("eligible",m["status"])
        self.assertFalse(m["publication"]["provider_write"])
    def test_missing_flush_blocks(self):
        e=evidence(); e["full_pipeline_flush"]={}
        self.assertTrue(gate.validate(e,POLICY))
    def test_failed_flush_blocks(self):
        e=evidence(); e["full_pipeline_flush"]["conclusion"]="failure"
        self.assertTrue(gate.validate(e,POLICY))
    def test_plan_or_rehearsal_is_not_release_evidence(self):
        e=evidence(); e["full_pipeline_flush"]["execution_mode"]="rehearsal"
        self.assertTrue(gate.validate(e,POLICY))
    def test_revision_mismatch_blocks(self):
        e=evidence(); e["full_pipeline_flush"]["source_revision"]="c"*40
        self.assertTrue(gate.validate(e,POLICY))
    def test_incomplete_stage_inventory_blocks(self):
        e=evidence(); e["full_pipeline_flush"]["phase_inventory_complete"]=False
        self.assertTrue(gate.validate(e,POLICY))
    def test_any_failed_phase_blocks(self):
        e=evidence(); e["full_pipeline_flush"]["phase_results"]["mirror_phase"]="failure"
        self.assertTrue(gate.validate(e,POLICY))
    def test_missing_phase_blocks(self):
        e=evidence(); del e["full_pipeline_flush"]["phase_results"]["finalize"]
        self.assertTrue(gate.validate(e,POLICY))
    def test_flush_repository_must_match_source_repository(self):
        e=evidence(); e["full_pipeline_flush"]["repository"]["canonical_url"]="https://github.com/other/repo"
        self.assertTrue(gate.validate(e,POLICY))
    def test_rust_build_must_be_project_specific(self):
        e=evidence(); e["rust_build"]["adapter_id"]=""
        self.assertTrue(gate.validate(e,POLICY))
    def test_unlocked_build_blocks(self):
        e=evidence(); e["rust_build"]["locked"]=False
        self.assertTrue(gate.validate(e,POLICY))
    def test_networked_build_blocks(self):
        e=evidence(); e["rust_build"]["network_disabled"]=False
        self.assertTrue(gate.validate(e,POLICY))
    def test_wrong_rust_revision_blocks(self):
        e=evidence(); e["rust_build"]["source_revision"]="c"*40
        self.assertTrue(gate.validate(e,POLICY))
    def test_trust_required(self):
        e=evidence(); e["trust"]["status"]="unverified"
        self.assertTrue(gate.validate(e,POLICY))
    def test_deterministic_package_identity(self):
        e=evidence(); a=gate.build_manifest(e,[],POLICY)["package_id"]; b=gate.build_manifest(e,[],POLICY)["package_id"]
        self.assertEqual(a,b)
if __name__=="__main__": unittest.main()
