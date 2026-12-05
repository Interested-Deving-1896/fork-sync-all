"""Safety regression tests for the experimental Qt7/KDE7/KF7 lane."""
import importlib.util
import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("validate_qt7_staging", ROOT / "scripts" / "validate-qt7-kde7-kf7-staging.py")
MODULE = importlib.util.module_from_spec(SPEC)
assert SPEC.loader is not None
SPEC.loader.exec_module(MODULE)

class Qt7StagingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = json.loads((ROOT / "config" / "qt7-kde7-kf7-staging.json").read_text(encoding="utf-8"))

    def clone(self):
        return json.loads(json.dumps(self.data))

    def test_manifest_is_valid(self):
        self.assertEqual([], MODULE.validate(self.data))

    def test_rejects_fabricated_versions_or_dates(self):
        data = self.clone()
        data["release_policy"]["allow_synthetic_versions_or_dates"] = True
        self.assertTrue(any("synthetic" in e for e in MODULE.validate(data)))

    def test_rejects_stable_lane_contamination(self):
        data = self.clone()
        data["isolation"]["stable_package_replacement"] = True
        self.assertTrue(any("stable_package_replacement" in e for e in MODULE.validate(data)))

    def test_requires_both_existing_lanes_to_be_isolated(self):
        data = self.clone()
        data["isolation"]["isolated_from"] = ["current-qt6-kf6"]
        self.assertTrue(any("both existing lanes" in e for e in MODULE.validate(data)))

    def test_staging_must_remain_disabled(self):
        data = self.clone()
        data["staging"]["enabled"] = True
        self.assertTrue(any("disabled" in e for e in MODULE.validate(data)))

    def test_requires_global_authorization_gate(self):
        data = self.clone()
        data["authorization"]["require_global_authorization_gate_for_mutations"] = False
        self.assertTrue(any("Global Authorization Gate" in e for e in MODULE.validate(data)))

    def test_rejects_upstream_writes(self):
        data = self.clone()
        data["authorization"]["upstream_writes"] = True
        self.assertTrue(any("write upstream" in e for e in MODULE.validate(data)))

if __name__ == "__main__":
    unittest.main()
