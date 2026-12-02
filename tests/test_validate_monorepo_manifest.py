"""Negative and regression tests for the CGE manifest validator."""
from __future__ import annotations

import copy
import json
import unittest
from pathlib import Path

import yaml

from validate_monorepo_manifest import validate_manifest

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

    def test_approved_source_without_evidence_is_rejected(self):
        manifest = copy.deepcopy(self.manifest)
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

    def test_duplicate_sources_are_rejected_case_insensitively(self):
        manifest = copy.deepcopy(self.manifest)
        manifest["individual_sources"][1]["repository"] = manifest["individual_sources"][0]["repository"].upper()
        self.assertTrue(any("duplicate repository" in error for error in self.errors_for(manifest)))

    def test_organization_inventory_cannot_be_approved_as_an_import(self):
        manifest = copy.deepcopy(self.manifest)
        manifest["organization_sources"][0]["status"] = "approved"
        self.assertTrue(any("cannot be import approvals" in error for error in self.errors_for(manifest)))


if __name__ == "__main__":
    unittest.main()
