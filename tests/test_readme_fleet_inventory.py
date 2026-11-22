import importlib.util
import unittest
from pathlib import Path

MODULE_PATH = Path(__file__).resolve().parents[1] / "scripts" / "readme-fleet-inventory.py"
SPEC = importlib.util.spec_from_file_location("readme_fleet_inventory", MODULE_PATH)
MODULE = importlib.util.module_from_spec(SPEC)
assert SPEC and SPEC.loader
SPEC.loader.exec_module(MODULE)
build_inventory = MODULE.build_inventory


class FleetInventoryTests(unittest.TestCase):
    def test_import_and_mirror_membership_do_not_grant_write_access(self):
        report = build_inventory(
            [],
            [{"target_name": "external-tool", "platform": "github",
              "source_url": "https://github.com/upstream/external-tool"}],
            {"source": {"namespace": "Interested-Deving-1896"},
             "projects": [{"name": "mirror-tool", "readme_policy": "managed"}]},
            {"projects": {}},
        )
        by_name = {item["repository"]: item for item in report["projects"]}
        imported = by_name["Interested-Deving-1896/external-tool"]
        mirrored = by_name["Interested-Deving-1896/mirror-tool"]
        self.assertEqual(imported["write_authority"], "none")
        self.assertEqual(imported["classification"], "external-or-registered-import")
        self.assertEqual(mirrored["write_authority"], "none")
        self.assertEqual(mirrored["classification"], "mirror-audit-only")
        self.assertFalse(report["safety"]["writes_performed"])

    def test_protected_and_disabled_consumers_are_not_writable(self):
        report = build_inventory(
            [{"name": "protected-repo", "tier": "protected"},
             {"name": "paused-repo", "tier": "managed", "disabled": True}],
            [], {"source": {"namespace": "Interested-Deving-1896"}, "projects": []},
            {"projects": {}},
        )
        by_name = {item["repository"]: item for item in report["projects"]}
        self.assertEqual(by_name["Interested-Deving-1896/protected-repo"]["write_authority"], "none")
        self.assertEqual(by_name["Interested-Deving-1896/paused-repo"]["write_authority"], "none")

    def test_duplicate_consumer_declaration_is_reported(self):
        report = build_inventory(
            [{"name": "same"}, {"name": "same"}], [],
            {"source": {"namespace": "Interested-Deving-1896"}, "projects": []},
            {"projects": {}},
        )
        item = report["projects"][0]
        self.assertIn("duplicate template-consumer declaration", item["findings"])


if __name__ == "__main__":
    unittest.main()
