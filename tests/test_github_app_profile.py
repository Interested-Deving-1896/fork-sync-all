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

    def test_accepts_uaapi_downstream_class_without_granting_access(self):
        self.assertIn("uaapi_downstream", self.profile["installation_policy"]["allowed_repository_classes"])
        result = module.validate(self.profile)
        self.assertEqual(result["installation_authorization"], "not_granted")
        self.assertFalse(result["execution_enabled"])
        self.assertTrue(any("each organization must install/authorize" in item for item in result["limitations"]))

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

    def test_rejects_unregistered_repository_class(self):
        self.profile["installation_policy"]["allowed_repository_classes"].append("personal")
        with self.assertRaises(module.ProfileError):
            module.validate(self.profile)

    def test_requires_explicit_human_actions(self):
        self.profile["human_actions"] = []
        with self.assertRaises(module.ProfileError):
            module.validate(self.profile)


if __name__ == "__main__":
    unittest.main()
