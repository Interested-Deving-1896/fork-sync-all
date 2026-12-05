import copy
import sys
import unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from docs_trigger import evaluate

def fixtures():
    sha = "a" * 40
    evidence = {
        "schema_version": 1, "docs_profile_id": "fsa-docs",
        "change": {"id": "pr-42", "mode": "merged_green",
            "repository": {"provider": "github", "instance": "https://github.com", "namespace": "Interested-Deving-1896", "name": "fork-sync-all", "id": "1168744302"},
            "target_ref": "refs/heads/main", "resulting_sha": sha,
            "changed_paths": ["scripts/readme_policy.py", "config/engine-map.json"]},
        "verification": {
            "merge": {"verified": True, "target_ref": "refs/heads/main", "resulting_sha": sha, "evidence_ref": "provider://merge/42", "repository_id": "1168744302"},
            "report": {"verified": True, "kind": "merged", "resulting_sha": sha, "evidence_ref": "report://merged/42", "repository_id": "1168744302", "target_ref": "refs/heads/main"},
            "checks": {"revision_sha": sha, "inventory_complete": True, "required_set_known": True,
                "items": [{"id": "ci", "required": True, "state": "success", "revision_sha": sha, "evidence_ref": "checks://ci/42", "repository_id": "1168744302"}]}}
    }
    policy = {"schema_version": 1,
        "allowed_repositories": [{"provider": "github", "instance": "https://github.com", "namespace": "Interested-Deving-1896", "name": "fork-sync-all", "id": "1168744302"}],
        "profiles": {"fsa-docs": {"id": "fsa-docs", "version": "1", "dependency_map_version": "1", "enabled": True,
            "allowed_modes": ["merged_green", "committed_green"], "allowed_refs": ["refs/heads/main"], "dependency_map_complete": True,
            "targets": [
                {"id": "architecture", "path": "DOCS/architecture.md", "owner": "canonical", "disposition": "writable", "source_globs": ["scripts/**", "config/**"]},
                {"id": "delegated", "path": "README.md", "owner": "delegated", "disposition": "delegated", "source_globs": ["scripts/**"]}]}}}
    return evidence, policy

class DocsTriggerTests(unittest.TestCase):
    def test_verified_green_merge_plans_only_canonical_target(self):
        ev, policy = fixtures(); result = evaluate(ev, policy)
        self.assertTrue(result["eligible"])
        self.assertEqual(result["decision"], "plan_only")
        self.assertEqual([x["id"] for x in result["targets"]], ["architecture"])
        self.assertEqual(result["dispatch"], "not_dispatched")
    def test_unverified_merge_blocks(self):
        ev, policy = fixtures(); ev["verification"]["merge"]["verified"] = False
        self.assertFalse(evaluate(ev, policy)["eligible"])
    def test_wrong_sha_checks_block(self):
        ev, policy = fixtures(); ev["verification"]["checks"]["revision_sha"] = "b" * 40
        self.assertFalse(evaluate(ev, policy)["eligible"])
    def test_skipped_required_check_blocks(self):
        ev, policy = fixtures(); ev["verification"]["checks"]["items"][0]["state"] = "skipped"
        self.assertFalse(evaluate(ev, policy)["eligible"])
    def test_incomplete_inventory_blocks(self):
        ev, policy = fixtures(); ev["verification"]["checks"]["inventory_complete"] = False
        self.assertFalse(evaluate(ev, policy)["eligible"])
    def test_unknown_requiredness_blocks(self):
        ev, policy = fixtures(); ev["verification"]["checks"]["required_set_known"] = False
        self.assertFalse(evaluate(ev, policy)["eligible"])
    def test_missing_requiredness_blocks(self):
        ev, policy = fixtures(); del ev["verification"]["checks"]["items"][0]["required"]
        self.assertFalse(evaluate(ev, policy)["eligible"])
    def test_no_required_checks_blocks(self):
        ev, policy = fixtures(); ev["verification"]["checks"]["items"][0]["required"] = False
        self.assertFalse(evaluate(ev, policy)["eligible"])
    def test_incomplete_dependency_map_blocks(self):
        ev, policy = fixtures(); policy["profiles"]["fsa-docs"]["dependency_map_complete"] = False
        self.assertFalse(evaluate(ev, policy)["eligible"])
    def test_unapproved_ref_blocks(self):
        ev, policy = fixtures(); ev["change"]["target_ref"] = "refs/heads/feature"
        self.assertFalse(evaluate(ev, policy)["eligible"])
    def test_unallowlisted_repository_blocks(self):
        ev, policy = fixtures(); ev["change"]["repository"]["id"] = "other"
        self.assertFalse(evaluate(ev, policy)["eligible"])
    def test_unverified_commit_blocks(self):
        ev, policy = fixtures(); ev["change"]["mode"] = "committed_green"
        ev["verification"]["remote_ref"] = {"verified": False, "ref": "refs/heads/main", "sha": "a" * 40, "evidence_ref": "provider://ref/main", "repository_id": "1168744302"}
        ev["verification"]["report"]["kind"] = "committed"
        self.assertFalse(evaluate(ev, policy)["eligible"])
    def test_path_traversal_blocks(self):
        ev, policy = fixtures(); ev["change"]["changed_paths"] = ["../secrets.txt"]
        self.assertFalse(evaluate(ev, policy)["eligible"])
    def test_no_matched_target_blocks(self):
        ev, policy = fixtures(); ev["change"]["changed_paths"] = ["src/unrelated.py"]
        self.assertFalse(evaluate(ev, policy)["eligible"])
    def test_idempotency_key_is_stable(self):
        ev, policy = fixtures()
        self.assertEqual(evaluate(ev, policy)["idempotency_key"], evaluate(copy.deepcopy(ev), policy)["idempotency_key"])

if __name__ == "__main__":
    unittest.main()
