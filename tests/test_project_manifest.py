from __future__ import annotations

import copy
import json
import unittest
from pathlib import Path

import yaml

from validate_project_manifest import validate_manifest
from plan_project_assembly import build_plan


ROOT = Path(__file__).resolve().parents[1]


class ProjectManifestTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.schema = json.loads((ROOT / "schemas/project-assembly-manifest.schema.json").read_text())
        cls.manifest = yaml.safe_load((ROOT / "config/project-manifests/ndglsp.yml").read_text())

    def test_reference_manifest_is_valid(self):
        self.assertEqual(validate_manifest(self.manifest, self.schema), [])

    def test_rejects_missing_campaign_finance_firewall(self):
        candidate = copy.deepcopy(self.manifest)
        candidate["safeguards"]["no_campaign_finance"] = False
        self.assertTrue(any("no_campaign_finance" in error for error in validate_manifest(candidate, self.schema)))

    def test_rejects_duplicate_workstream_ids(self):
        candidate = copy.deepcopy(self.manifest)
        candidate["workstreams"].append(copy.deepcopy(candidate["workstreams"][0]))
        self.assertTrue(any("duplicate id" in error for error in validate_manifest(candidate, self.schema)))

    def test_rejects_operational_workstream_status(self):
        candidate = copy.deepcopy(self.manifest)
        candidate["workstreams"][0]["status"] = "operational"
        self.assertTrue(any("operational status is prohibited" in error for error in validate_manifest(candidate, self.schema)))

    def test_plan_is_deterministic_and_read_only(self):
        first = build_plan(self.manifest)
        second = build_plan(self.manifest)
        self.assertEqual(first, second)
        self.assertTrue(first["execution_blocked"])
        self.assertFalse(first["writes_performed"])
        self.assertTrue(all(not task["write_enabled"] for task in first["tasks"]))
        self.assertTrue(all(task["human_review_required"] for task in first["tasks"]))


if __name__ == "__main__":
    unittest.main()
