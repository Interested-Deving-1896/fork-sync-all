import json
import unittest
from pathlib import Path

from validate_manifest import validate


FIXTURE = Path(__file__).with_name("manifest.example.json")


class ChargebeeManifestTests(unittest.TestCase):
    def setUp(self):
        self.data = json.loads(FIXTURE.read_text(encoding="utf-8"))

    def test_example_manifest_is_valid(self):
        self.assertEqual(validate(self.data), [])

    def test_live_mutations_are_rejected(self):
        self.data["capabilities"]["mutations"] = True
        self.assertIn("mutations must remain disabled in the qualification phase", validate(self.data))

    def test_checkout_is_disabled(self):
        self.data["capabilities"]["checkout"] = True
        self.assertIn("checkout must remain disabled in the qualification phase", validate(self.data))

    def test_secret_material_is_rejected(self):
        self.data["environment"]["api_key"] = "sk_test_not-a-real-key"
        self.assertTrue(any("credential material" in error for error in validate(self.data)))

    def test_arbitrary_host_is_rejected(self):
        self.data["api"]["base_url_policy"] = "caller_supplied_url"
        self.assertIn("arbitrary API base URLs are prohibited", validate(self.data))

    def test_untrusted_secret_reference_is_rejected(self):
        self.data["environment"]["secret_ref"] = "https://example.invalid/key"
        self.assertIn("environment.secret_ref must be a supported secret-manager reference", validate(self.data))

    def test_network_exposure_is_rejected(self):
        self.data["security"]["network_access_enabled"] = True
        self.assertIn("security.network_access_enabled must be false", validate(self.data))


if __name__ == "__main__":
    unittest.main()
