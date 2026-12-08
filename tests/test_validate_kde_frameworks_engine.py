"""Regression tests for the KDE Frameworks lifecycle manifest contract."""
import importlib.util
import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location(
    "validate_kde_frameworks_engine",
    ROOT / "scripts" / "validate-kde-frameworks-engine.py",
)
MODULE = importlib.util.module_from_spec(SPEC)
assert SPEC.loader is not None
SPEC.loader.exec_module(MODULE)

class KDEFrameworksManifestTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.manifest = json.loads(
            (ROOT / "config" / "kde-frameworks-engine.json").read_text(encoding="utf-8")
        )

    def test_checked_in_manifest_is_valid(self):
        self.assertEqual([], MODULE.validate(self.manifest))

    def test_rejects_automatic_major_upgrade(self):
        data = json.loads(json.dumps(self.manifest))
        data["migration"]["live_system_upgrade"] = True
        self.assertTrue(any("live_system_upgrade" in e for e in MODULE.validate(data)))

    def test_rejects_automatic_upstream_writes(self):
        data = json.loads(json.dumps(self.manifest))
        data["migration"]["automatic_upstream_commits"] = True
        self.assertTrue(any("automatic_upstream_commits" in e for e in MODULE.validate(data)))

    def test_requires_both_major_version_lanes(self):
        data = json.loads(json.dumps(self.manifest))
        data["compatibility_lanes"] = [data["compatibility_lanes"][1]]
        self.assertTrue(any("both legacy" in e for e in MODULE.validate(data)))

    def test_rejects_enabled_unqualified_targets(self):
        data = json.loads(json.dumps(self.manifest))
        data["targets"][0]["enabled"] = True
        self.assertTrue(any("disabled and not-run" in e for e in MODULE.validate(data)))

    def test_requires_global_authorization_gate(self):
        data = json.loads(json.dumps(self.manifest))
        data["authorization"]["require_global_authorization_gate_for_mutations"] = False
        self.assertTrue(any("require_global_authorization_gate_for_mutations" in e for e in MODULE.validate(data)))

    def test_rejects_non_https_upstream_origin(self):
        data = json.loads(json.dumps(self.manifest))
        data["origins"]["kde_frameworks"] = "http://invent.kde.org/frameworks"
        self.assertTrue(any("HTTPS" in e for e in MODULE.validate(data)))


    def test_rejects_malformed_nested_values_without_crashing(self):
        malformed_values = [
            ("release_policy", "not-an-object"),
            ("compatibility_lanes", {"id": "not-a-list"}),
            ("migration", []),
            ("targets", [None]),
            ("lifecycle_stages", [None]),
            ("authorization", "not-an-object"),
            ("evidence", ["", None]),
        ]
        for key, value in malformed_values:
            with self.subTest(key=key):
                data = json.loads(json.dumps(self.manifest))
                data[key] = value
                errors = MODULE.validate(data)
                self.assertTrue(errors, f"{key} should be rejected")

    def test_rejects_non_string_release_channels_without_crashing(self):
        data = json.loads(json.dumps(self.manifest))
        data["release_policy"]["channels"] = [["stable"]]
        self.assertTrue(MODULE.validate(data))

    def test_rejects_non_string_lane_identifiers_without_crashing(self):
        data = json.loads(json.dumps(self.manifest))
        data["compatibility_lanes"][0]["id"] = []
        self.assertTrue(MODULE.validate(data))

if __name__ == "__main__":
    unittest.main()
