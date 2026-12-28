import importlib.util
import unittest
from pathlib import Path

SCRIPT = Path(__file__).parents[1] / "scripts" / "git_repository_verified_release_build.py"
SPEC = importlib.util.spec_from_file_location("git_release", SCRIPT)
gate = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(gate)
REV, DIGEST = "a" * 40, "b" * 64
POLICY = {"engine_id": "agnostic-git-repository-verified-release-build",
          "required_source_status": "verified",
          "package": {"format": "fsa-git-repository-release-v1", "namespace": "FSA Verified Git Repository Releases"}}

def evidence():
    return {"schema_version": 1, "engine_id": POLICY["engine_id"],
      "repository": {"provider": "github", "owner": "example", "name": "repo", "canonical_url": "https://github.com/example/repo"},
      "source_revision": REV,
      "git_source": {"status": "verified", "source_ref": "refs/heads/main", "resolved_revision": REV, "fetch_run_id": "fetch-1", "bundle_sha256": DIGEST},
      "integrity": {"status": "verified", "object_format": "sha1", "verified_revision": REV},
      "policy_validation": {"status": "passed", "policy_id": "source-policy-v1", "source_revision": REV},
      "trust": {"status": "verified", "verifier_id": "trusted-ci", "statement_sha256": DIGEST}}

class GitRepositoryReleaseTests(unittest.TestCase):
    def test_complete_source_evidence_is_eligible(self):
        e = evidence()
        blockers = gate.validate(e, POLICY)
        self.assertEqual([], blockers)
        manifest = gate.build_manifest(e, blockers, POLICY)
        self.assertEqual("eligible", manifest["status"])
        self.assertFalse(manifest["publication"]["published"])
        self.assertFalse(manifest["downstream"]["eligible_for_meta_mirror_namespace"])
    def test_missing_git_source_blocks(self):
        e = evidence(); e["git_source"]["status"] = "missing"
        self.assertTrue(gate.validate(e, POLICY))
    def test_source_revision_must_match_resolved_revision(self):
        e = evidence(); e["git_source"]["resolved_revision"] = "c" * 40
        self.assertTrue(gate.validate(e, POLICY))
    def test_full_commit_sha_required(self):
        e = evidence(); e["source_revision"] = "main"
        self.assertTrue(gate.validate(e, POLICY))
    def test_bundle_digest_required(self):
        e = evidence(); e["git_source"]["bundle_sha256"] = "bad"
        self.assertTrue(gate.validate(e, POLICY))
    def test_integrity_evidence_required(self):
        e = evidence(); e["integrity"]["status"] = "failed"
        self.assertTrue(gate.validate(e, POLICY))
    def test_integrity_revision_must_match(self):
        e = evidence(); e["integrity"]["verified_revision"] = "c" * 40
        self.assertTrue(gate.validate(e, POLICY))
    def test_source_policy_must_pass(self):
        e = evidence(); e["policy_validation"]["status"] = "failed"
        self.assertTrue(gate.validate(e, POLICY))
    def test_policy_revision_must_match(self):
        e = evidence(); e["policy_validation"]["source_revision"] = "c" * 40
        self.assertTrue(gate.validate(e, POLICY))
    def test_trusted_verifier_required(self):
        e = evidence(); e["trust"]["status"] = "unverified"
        self.assertTrue(gate.validate(e, POLICY))
    def test_identity_required(self):
        e = evidence(); e["repository"] = {}
        self.assertTrue(gate.validate(e, POLICY))
    def test_missing_evidence_fails_closed(self):
        self.assertTrue(gate.validate({}, POLICY))
    def test_release_id_is_deterministic(self):
        e = evidence()
        a = gate.build_manifest(e, [], POLICY)["release_id"]
        b = gate.build_manifest(e, [], POLICY)["release_id"]
        self.assertEqual(a, b)
    def test_malformed_manifest_is_blocked(self):
        m = gate.build_manifest({}, ["invalid"], POLICY)
        self.assertEqual("blocked", m["status"])

if __name__ == "__main__":
    unittest.main()
