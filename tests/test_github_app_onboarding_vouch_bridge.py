from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts.github_app_onboarding_vouch_bridge import evaluate


class GitHubAppOnboardingVouchBridgeTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        (self.root / "config").mkdir()
        (self.root / "scripts").mkdir()
        (self.root / "config/github-app-onboarding-vouch-bridge.json").write_text(json.dumps({
            "bridge_id": "fsa.github-app.onboarding-vouch",
            "profile": "config/profile.json",
            "attestation": "config/attestation.json",
            "validator": "scripts/validator.py"
        }))
        (self.root / "config/profile.json").write_text(json.dumps({
            "profile_id": "fsa.github-app.control-plane",
            "status": "candidate",
            "app_identity": {"app_id": 6079928}
        }))

    def tearDown(self):
        self.temp.cleanup()

    def test_missing_attestation_is_observation_only(self):
        result = evaluate("owner/repo", "contributor", self.root)
        self.assertEqual(result["installation_evidence_state"], "missing")
        self.assertEqual(result["human_vouch_status"], "not_evaluated")
        self.assertEqual(result["human_trust_tier"], "unchanged")
        self.assertFalse(result["authorization_granted"])
        self.assertFalse(result["execution_enabled"])

    def test_structural_candidate_does_not_become_verified_or_vouched(self):
        (self.root / "config/attestation.json").write_text(json.dumps({
            "signed_payload": {
                "installation": {
                    "repository_relationships": [
                        {"canonical_source": "owner/repo"}
                    ]
                }
            }
        }))
        completed = type("Completed", (), {
            "returncode": 0,
            "stdout": json.dumps({
                "signature_status": "not_cryptographically_verified",
                "installation_verification": "not_verified",
                "execution_enabled": False
            }),
            "stderr": ""
        })()
        with patch("scripts.github_app_onboarding_vouch_bridge.subprocess.run", return_value=completed):
            result = evaluate("owner/repo", "contributor", self.root)
        self.assertEqual(result["installation_evidence_state"], "candidate_structurally_valid_unverified")
        self.assertTrue(result["target_repository_binding_present"])
        self.assertEqual(result["installation_verification"], "not_verified")
        self.assertEqual(result["human_vouch_status"], "not_evaluated")
        self.assertEqual(result["human_trust_tier"], "unchanged")
        self.assertFalse(result["authorization_granted"])
        self.assertFalse(result["execution_enabled"])

    def test_target_mismatch_is_not_admitted(self):
        (self.root / "config/attestation.json").write_text(json.dumps({
            "signed_payload": {
                "installation": {
                    "repository_relationships": [
                        {"canonical_source": "owner/other"}
                    ]
                }
            }
        }))
        completed = type("Completed", (), {
            "returncode": 0,
            "stdout": json.dumps({"signature_status": "not_cryptographically_verified"}),
            "stderr": ""
        })()
        with patch("scripts.github_app_onboarding_vouch_bridge.subprocess.run", return_value=completed):
            result = evaluate("owner/repo", None, self.root)
        self.assertEqual(result["installation_evidence_state"], "target_not_in_candidate_attestation")
        self.assertFalse(result["target_repository_binding_present"])
        self.assertFalse(result["execution_enabled"])

    def test_invalid_attestation_fails_closed(self):
        (self.root / "config/attestation.json").write_text("{}")
        completed = type("Completed", (), {"returncode": 2, "stdout": "", "stderr": "invalid"})()
        with patch("scripts.github_app_onboarding_vouch_bridge.subprocess.run", return_value=completed):
            result = evaluate("owner/repo", None, self.root)
        self.assertEqual(result["installation_evidence_state"], "invalid")
        self.assertFalse(result["authorization_granted"])


if __name__ == "__main__":
    unittest.main()
