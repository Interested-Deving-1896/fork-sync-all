import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "monorepo-import-preflight.py"
VALID = {
    "schema_version": "1.0",
    "destination": {"owner": "Interested-Deving-1896", "name": "sample-monorepo", "branch": "main", "private": True},
    "sources": [{
        "id": "kernel",
        "url": "https://github.com/example/kernel.git",
        "ref": "refs/heads/main",
        "commit_sha": "a" * 40,
        "path": "kernel",
        "license_evidence": {
            "spdx_expression": "GPL-2.0-only",
            "evidence_url": "https://github.com/example/kernel/blob/main/COPYING",
            "review_status": "approved"
        }
    }]
}


class TestMonorepoImportPreflight(unittest.TestCase):
    def run_manifest(self, manifest):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "manifest.json"
            path.write_text(json.dumps(manifest), encoding="utf-8")
            return subprocess.run(
                [sys.executable, str(SCRIPT), "--manifest", str(path)],
                capture_output=True, text=True, check=False
            )

    def test_valid_manifest_emits_deterministic_read_only_plan(self):
        first = self.run_manifest(VALID)
        second = self.run_manifest(VALID)
        self.assertEqual(first.returncode, 0, first.stderr)
        plan = json.loads(first.stdout)
        self.assertEqual(first.stdout, second.stdout)
        self.assertEqual(plan["status"], "planned")
        self.assertFalse(plan["execution_eligible"])
        self.assertEqual(plan["checks"]["remote_refs"], "not_checked")
        self.assertEqual(plan["checks"]["provider_permissions"], "not_checked")
        self.assertEqual(len(plan["plan_sha256"]), 64)

    def test_unreviewed_license_blocks_plan(self):
        manifest = json.loads(json.dumps(VALID))
        manifest["sources"][0]["license_evidence"]["review_status"] = "pending"
        result = self.run_manifest(manifest)
        self.assertEqual(result.returncode, 0, result.stderr)
        plan = json.loads(result.stdout)
        self.assertEqual(plan["status"], "blocked")
        self.assertEqual(plan["license_blockers"], ["kernel"])

    def test_commit_must_be_full_immutable_object_id(self):
        manifest = json.loads(json.dumps(VALID))
        manifest["sources"][0]["commit_sha"] = "main"
        result = self.run_manifest(manifest)
        self.assertEqual(result.returncode, 2)
        self.assertIn("full 40- or 64-character", result.stderr)

    def test_embedded_credentials_are_rejected(self):
        manifest = json.loads(json.dumps(VALID))
        manifest["sources"][0]["url"] = "https://user:token@example.com/repo.git"
        result = self.run_manifest(manifest)
        self.assertEqual(result.returncode, 2)
        self.assertIn("must not embed credentials", result.stderr)

    def test_path_traversal_is_rejected(self):
        manifest = json.loads(json.dumps(VALID))
        manifest["sources"][0]["path"] = "../escape"
        result = self.run_manifest(manifest)
        self.assertEqual(result.returncode, 2)
        self.assertIn("unsafe path component", result.stderr)

    def test_parent_child_destination_path_collisions_are_rejected(self):
        manifest = json.loads(json.dumps(VALID))
        second = json.loads(json.dumps(VALID["sources"][0]))
        second["id"] = "kernel-subtree"
        second["path"] = "kernel/subtree"
        manifest["sources"].append(second)
        result = self.run_manifest(manifest)
        self.assertEqual(result.returncode, 2)
        self.assertIn("destination path collision", result.stderr)

    def test_malformed_license_status_type_is_rejected(self):
        manifest = json.loads(json.dumps(VALID))
        manifest["sources"][0]["license_evidence"]["review_status"] = []
        result = self.run_manifest(manifest)
        self.assertEqual(result.returncode, 2)
        self.assertIn("review_status is invalid", result.stderr)

    def test_duplicate_destination_paths_are_rejected(self):
        manifest = json.loads(json.dumps(VALID))
        second = json.loads(json.dumps(VALID["sources"][0]))
        second["id"] = "kernel-copy"
        manifest["sources"].append(second)
        result = self.run_manifest(manifest)
        self.assertEqual(result.returncode, 2)
        self.assertIn("destination path collision", result.stderr)

    def test_unknown_manifest_fields_are_rejected(self):
        manifest = json.loads(json.dumps(VALID))
        manifest["skip_license_check"] = True
        result = self.run_manifest(manifest)
        self.assertEqual(result.returncode, 2)
        self.assertIn("unknown", result.stderr)


if __name__ == "__main__":
    unittest.main()
