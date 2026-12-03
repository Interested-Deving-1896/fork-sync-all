"""Negative and regression tests for the CGE manifest validator."""
from __future__ import annotations

import copy
import json
import unittest
from pathlib import Path

import yaml

from validate_monorepo_manifest import validate_manifest
from plan_monorepo_assembly import build_plan

ROOT = Path(__file__).resolve().parents[1]


class ManifestValidationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.manifest = yaml.safe_load((ROOT / "config/monorepo-manifests/canada-government-engine.yml").read_text())
        cls.schema = json.loads((ROOT / "schemas/monorepo-manifest.schema.json").read_text())

    def errors_for(self, manifest):
        return validate_manifest(manifest, self.schema)

    def test_candidate_inventory_is_valid(self):
        self.assertEqual([], self.errors_for(copy.deepcopy(self.manifest)))

    def test_read_only_plan_does_not_promote_candidates(self):
        plan = build_plan(copy.deepcopy(self.manifest))
        self.assertEqual(0, plan["sources_approved"])
        self.assertEqual([], plan["sources"])
        self.assertTrue(plan["dry_run"])
        self.assertFalse(plan["writes_performed"])
        self.assertTrue(plan["execution_blocked"])

    def test_read_only_plan_includes_only_pinned_approved_sources(self):
        manifest = copy.deepcopy(self.manifest)
        manifest["project"]["status"] = "approved"
        source = manifest["individual_sources"][0]
        source.update({
            "status": "approved",
            "license": "Apache-2.0",
            "source_commit": "a" * 40,
            "evidence": ["https://github.com/example/repo/blob/main/LICENSE"],
            "approval": {
                "approved_by": "reviewer",
                "approved_at": "2026-12-03T12:00:00Z",
                "evidence_url": "https://example.com/approval"
            },
        })
        plan = build_plan(manifest)
        self.assertEqual(1, plan["sources_approved"])
        self.assertEqual("a" * 40, plan["sources"][0]["source_commit"])
        self.assertEqual("civic/government-github-com", plan["sources"][0]["destination"])
        self.assertEqual("reviewer", plan["sources"][0]["approval"]["approved_by"])
        self.assertFalse(plan["writes_performed"])

    def test_approved_source_without_evidence_is_rejected(self):
        manifest = copy.deepcopy(self.manifest)
        manifest["project"]["status"] = "approved"
        source = manifest["individual_sources"][0]
        source["status"] = "approved"
        source["destination"] = "civic/example"
        errors = self.errors_for(manifest)
        self.assertTrue(any("license evidence" in error for error in errors))
        self.assertTrue(any("commit SHA" in error for error in errors))
        self.assertTrue(any("evidence references" in error for error in errors))

    def test_path_traversal_is_rejected(self):
        manifest = copy.deepcopy(self.manifest)
        manifest["individual_sources"][0]["destination"] = "civic/../../outside"
        self.assertTrue(any("unsafe destination" in error for error in self.errors_for(manifest)))

    def test_duplicate_destinations_are_rejected_case_insensitively(self):
        manifest = copy.deepcopy(self.manifest)
        manifest["individual_sources"][1]["destination"] = manifest["individual_sources"][0]["destination"].upper()
        self.assertTrue(any("duplicate destination" in error for error in self.errors_for(manifest)))

    def test_overlapping_destination_paths_are_rejected(self):
        manifest = copy.deepcopy(self.manifest)
        manifest["individual_sources"][1]["destination"] = manifest["individual_sources"][0]["destination"] + "/nested"
        self.assertTrue(any("overlaps another source path" in error for error in self.errors_for(manifest)))

    def test_duplicate_sources_are_rejected_case_insensitively(self):
        manifest = copy.deepcopy(self.manifest)
        manifest["individual_sources"][1]["repository"] = manifest["individual_sources"][0]["repository"].upper()
        self.assertTrue(any("duplicate repository" in error for error in self.errors_for(manifest)))


    def test_source_cannot_be_approved_while_project_is_inventory(self):
        manifest = copy.deepcopy(self.manifest)
        source = manifest["individual_sources"][0]
        source.update({
            "status": "approved",
            "license": "Apache-2.0",
            "source_commit": "a" * 40,
            "evidence": ["https://github.com/example/repo/blob/main/LICENSE"],
            "approval": {
                "approved_by": "reviewer",
                "approved_at": "2026-12-03T12:00:00Z",
                "evidence_url": "https://example.com/approval"
            },
        })
        self.assertTrue(any("project.status must be 'approved'" in error for error in self.errors_for(manifest)))


    def test_approved_source_requires_source_level_approval_record(self):
        manifest = copy.deepcopy(self.manifest)
        manifest["project"]["status"] = "approved"
        source = manifest["individual_sources"][0]
        source.update({
            "status": "approved",
            "license": "Apache-2.0",
            "source_commit": "a" * 40,
            "evidence": ["https://github.com/example/repo/blob/main/LICENSE"],
        })
        self.assertTrue(any("source-level approval record" in error for error in self.errors_for(manifest)))

    def test_approved_source_requires_https_evidence(self):
        manifest = copy.deepcopy(self.manifest)
        manifest["project"]["status"] = "approved"
        source = manifest["individual_sources"][0]
        source.update({
            "status": "approved",
            "license": "Apache-2.0",
            "source_commit": "a" * 40,
            "evidence": ["http://example.com/license"],
            "approval": {
                "approved_by": "reviewer",
                "approved_at": "2026-12-03T12:00:00Z",
                "evidence_url": "https://example.com/approval"
            },
        })
        self.assertTrue(any("evidence must use absolute HTTPS" in error for error in self.errors_for(manifest)))

    def test_git_metadata_and_windows_paths_are_rejected(self):
        manifest = copy.deepcopy(self.manifest)
        manifest["individual_sources"][0]["destination"] = "civic/.git/config"
        self.assertTrue(any("unsafe destination" in error for error in self.errors_for(manifest)))
        manifest["individual_sources"][0]["destination"] = "civic/..\\outside"
        self.assertTrue(any("unsafe destination" in error for error in self.errors_for(manifest)))

    def test_organization_inventory_cannot_be_approved_as_an_import(self):
        manifest = copy.deepcopy(self.manifest)
        manifest["organization_sources"][0]["status"] = "approved"
        self.assertTrue(any("cannot be import approvals" in error for error in self.errors_for(manifest)))


if __name__ == "__main__":
    unittest.main()
