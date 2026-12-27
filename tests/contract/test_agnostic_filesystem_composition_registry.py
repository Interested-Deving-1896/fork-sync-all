import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
REGISTRY = ROOT / "config/agnostic-filesystem-composition/sources.json"
SCHEMA = ROOT / "schemas/agnostic-filesystem-composition/v1/filesystem-composition-contract.schema.json"

class FilesystemCompositionRegistryTests(unittest.TestCase):
    def setUp(self):
        self.registry = json.loads(REGISTRY.read_text(encoding="utf-8"))
        self.schema = json.loads(SCHEMA.read_text(encoding="utf-8"))

    def test_registry_is_proposal_only_and_inert(self):
        self.assertEqual(self.registry["status"], "proposal-only")
        activation = self.registry["activation"]
        self.assertTrue(activation["manual_review_required"])
        for key in ("live_source_registration_enabled", "mount_execution_enabled",
                    "privileged_dispatch_enabled", "mirror_propagation_enabled", "promotion_enabled"):
            self.assertIs(activation[key], False)

    def test_canonical_schema_pin_is_immutable(self):
        pin = self.registry["canonical_contract"]
        self.assertEqual(pin["repository"], "Interested-Deving-1896/KPort")
        self.assertEqual(pin["commit"], "bc09a67e488aec23c6a61cb90d89803632501bc7")
        self.assertEqual(pin["contract_version"], "1.0.0")
        self.assertEqual(self.schema["properties"]["engine_id"]["const"], "agnostic-filesystem-composition")

    def test_backend_pins_and_licenses_are_distinct(self):
        sources = {source["backend"]: source for source in self.registry["sources"]}
        self.assertEqual(sources["pkgfs"]["source_commit"], "60835cf20307681c6d7bbb3047b27017ac776f2d")
        self.assertEqual(sources["pkgfs"]["license_spdx"], "GPL-2.0")
        self.assertEqual(sources["mergerfs"]["source_commit"], "b302cc7d5e818a1918b1394be9b2561b678cc38e")
        self.assertEqual(sources["mergerfs"]["license_spdx"], "ISC")
        self.assertEqual(sources["mergerfs"]["license_classifier"], "NOASSERTION")
        self.assertIn("LICENSE", sources["mergerfs"]["license_evidence_files"])
        self.assertIn("debian/copyright", sources["mergerfs"]["license_evidence_files"])
        self.assertEqual(sources["pkgfs"]["signature_status"], "unsigned")
        self.assertEqual(sources["mergerfs"]["signature_status"], "unsigned")

    def test_backend_semantics_remain_separate(self):
        sources = {source["backend"]: source for source in self.registry["sources"]}
        self.assertIn("first-root-wins", sources["pkgfs"]["capabilities"])
        self.assertIn("no-whiteouts", sources["mergerfs"]["limitations"])
        self.assertIn("not-overlayfs", sources["mergerfs"]["limitations"])

if __name__ == "__main__":
    unittest.main()
