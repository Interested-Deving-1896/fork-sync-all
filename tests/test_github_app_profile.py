import copy
import importlib.util
import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "validate-github-app-profile.py"
PROFILE = ROOT / "config" / "github-app-profile-fsa-candidate.json"
spec = importlib.util.spec_from_file_location("validate_github_app_profile", SCRIPT)
module = importlib.util.module_from_spec(spec)
assert spec.loader is not None
spec.loader.exec_module(module)


class GitHubAppProfileTests(unittest.TestCase):
    def setUp(self):
        self.profile = json.loads(PROFILE.read_text(encoding="utf-8"))

    def test_candidate_profile_validates_without_claiming_verification(self):
        result = module.validate(self.profile)
        self.assertTrue(result["valid"])
        self.assertEqual(result["verification_status"], "not_verified")
        self.assertEqual(result["installation_authorization"], "not_granted")
        self.assertFalse(result["execution_enabled"])
        self.assertEqual(result["vendor_id"], "fsa.vendor.fork-sync-all")

    def test_all_fsa_repository_relationships_are_mandatory(self):
        expected = {"fsa_managed", "fsa_mirrored", "fsa_imported", "fsa_template_consumer"}
        self.assertTrue(expected <= set(self.profile["installation_policy"]["allowed_repository_classes"]))

    def test_rejects_missing_fsa_repository_class(self):
        profile = copy.deepcopy(self.profile)
        profile["installation_policy"]["allowed_repository_classes"].remove("fsa_mirrored")
        with self.assertRaisesRegex(module.ProfileError, "all four FSA repository classes"):
            module.validate(profile)

    def test_rejects_unknown_repository_class(self):
        profile = copy.deepcopy(self.profile)
        profile["installation_policy"]["allowed_repository_classes"].append("personal")
        with self.assertRaisesRegex(module.ProfileError, "unknown classes"):
            module.validate(profile)

    def test_rejects_vendor_identity_substitution(self):
        profile = copy.deepcopy(self.profile)
        profile["vendor_binding"]["vendor_id"] = "other.vendor"
        with self.assertRaisesRegex(module.ProfileError, "canonical FSA vendor identity"):
            module.validate(profile)

    def test_rejects_write_permissions(self):
        self.profile["permissions"]["contents"] = "write"
        with self.assertRaisesRegex(module.ProfileError, "must not grant write"):
            module.validate(self.profile)

    def test_rejects_all_repositories_installation(self):
        self.profile["installation_policy"]["repository_selection"] = "all"
        with self.assertRaises(module.ProfileError):
            module.validate(self.profile)

    def test_rejects_webhooks_or_oauth_before_receiver_verification(self):
        self.profile["features"]["webhook"] = True
        with self.assertRaises(module.ProfileError):
            module.validate(self.profile)

    def test_requires_explicit_human_actions(self):
        self.profile["human_actions"] = []
        with self.assertRaises(module.ProfileError):
            module.validate(self.profile)


if __name__ == "__main__":
    unittest.main()
