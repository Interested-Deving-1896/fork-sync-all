import copy
import importlib.util
import json
import unittest
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "validate-github-app-installation-attestation.py"
PROFILE_PATH = ROOT / "config" / "github-app-profile-fsa-candidate.json"
spec = importlib.util.spec_from_file_location("validate_github_app_installation_attestation", SCRIPT)
module = importlib.util.module_from_spec(spec)
assert spec.loader is not None
spec.loader.exec_module(module)


def fixture():
    profile = json.loads(PROFILE_PATH.read_text(encoding="utf-8"))
    now = datetime(2026, 12, 8, 12, 0, tzinfo=timezone.utc)
    payload = {
        "profile_binding": {
            "profile_id": profile["profile_id"],
            "profile_version": profile["profile_version"],
            "profile_sha256": module._canonical_digest(profile)
        },
        "app_identity": {"app_id": 6079928, "slug": "fork-sync-all-control-plane"},
        "vendor_binding": copy.deepcopy(profile["vendor_binding"]),
        "app_owner": {"account": "Interested-Deving-1896", "account_type": "user"},
        "installation": {
            "installation_id": 123456,
            "account": "example-org",
            "account_type": "organization",
            "repository_selection": "selected",
            "repository_ids": [101, 202],
            "repository_relationships": [
                {"repository_id": 101, "relationship_class": "fsa_managed", "canonical_source": "https://github.com/Interested-Deving-1896/repo-a", "provenance_ref": "evidence:repo-a"},
                {"repository_id": 202, "relationship_class": "fsa_imported", "canonical_source": "https://github.com/upstream/repo-b", "provenance_ref": "evidence:repo-b"}
            ]
        },
        "observed_state": {
            "permissions": {"metadata": "read", "contents": "read", "actions": "read", "checks": "read", "pull_requests": "read"},
            "events": [],
            "features": {"oauth": False, "device_flow": False, "webhook": False},
            "observed_at": "2026-12-08T11:00:00Z"
        },
        "evidence": {
            "metadata_readback": {"source": "github_authenticated_api", "collected_at": "2026-12-08T11:00:00Z", "pagination_complete": True},
            "owner_identity": {"verified": True, "verified_at": "2026-12-08T11:05:00Z", "evidence_ref": "evidence:owner-1"},
            "permission_review": {"approved": True, "reviewed_at": "2026-12-08T11:10:00Z", "reviewer": "security-reviewer"},
            "private_key_custody": {"present": True, "custody_reference": "secret-ref:github-app-key", "public_fingerprint": "A" * 64}
        },
        "approvals": [{"role": "installation_owner", "account": "example-org", "approved_at": "2026-12-08T11:15:00Z", "evidence_ref": "approval:installation-owner"}],
        "issued_at": "2026-12-08T11:20:00Z",
        "expires_at": "2026-12-09T11:20:00Z"
    }
    signature = {"algorithm": "Ed25519", "key_id": "test-key-1", "payload_sha256": module._canonical_digest(payload), "value": "A" * 86 + "=="}
    return profile, {"schema_version": "1.0", "attestation_id": "test-attestation-0001", "status": "candidate", "signed_payload": payload, "signature": signature}, now


class InstallationAttestationTests(unittest.TestCase):
    def test_valid_structure_never_claims_signature_or_installation_verification(self):
        profile, attestation, now = fixture()
        result = module.validate(attestation, profile, now)
        self.assertTrue(result["valid"])
        self.assertEqual(result["signature_status"], "not_cryptographically_verified")
        self.assertEqual(result["installation_verification"], "not_verified")
        self.assertEqual(result["installation_authorization"], "not_granted")
        self.assertFalse(result["execution_enabled"])

    def test_rejects_profile_digest_drift(self):
        profile, attestation, now = fixture()
        attestation["signed_payload"]["profile_binding"]["profile_sha256"] = "0" * 64
        with self.assertRaisesRegex(module.AttestationError, "profile digest mismatch"):
            module.validate(attestation, profile, now)

    def test_rejects_app_identity_substitution(self):
        profile, attestation, now = fixture()
        attestation["signed_payload"]["app_identity"]["app_id"] = 999
        attestation["signature"]["payload_sha256"] = module._canonical_digest(attestation["signed_payload"])
        with self.assertRaisesRegex(module.AttestationError, "App identity mismatch"):
            module.validate(attestation, profile, now)

    def test_rejects_vendor_identity_substitution(self):
        profile, attestation, now = fixture()
        attestation["signed_payload"]["vendor_binding"]["vendor_id"] = "other.vendor"
        attestation["signature"]["payload_sha256"] = module._canonical_digest(attestation["signed_payload"])
        with self.assertRaisesRegex(module.AttestationError, "vendor identity binding mismatch"):
            module.validate(attestation, profile, now)

    def test_rejects_missing_repository_relationship_provenance(self):
        profile, attestation, now = fixture()
        attestation["signed_payload"]["installation"]["repository_relationships"][0]["provenance_ref"] = ""
        attestation["signature"]["payload_sha256"] = module._canonical_digest(attestation["signed_payload"])
        with self.assertRaisesRegex(module.AttestationError, "canonical_source and provenance_ref"):
            module.validate(attestation, profile, now)

    def test_rejects_relationship_class_not_in_profile(self):
        profile, attestation, now = fixture()
        attestation["signed_payload"]["installation"]["repository_relationships"][0]["relationship_class"] = "personal"
        attestation["signature"]["payload_sha256"] = module._canonical_digest(attestation["signed_payload"])
        with self.assertRaisesRegex(module.AttestationError, "not admitted"):
            module.validate(attestation, profile, now)

    def test_rejects_duplicate_repository_ids(self):
        profile, attestation, now = fixture()
        attestation["signed_payload"]["installation"]["repository_ids"] = [101, 101]
        attestation["signature"]["payload_sha256"] = module._canonical_digest(attestation["signed_payload"])
        with self.assertRaisesRegex(module.AttestationError, "unique positive integers"):
            module.validate(attestation, profile, now)

    def test_rejects_incomplete_pagination(self):
        profile, attestation, now = fixture()
        attestation["signed_payload"]["evidence"]["metadata_readback"]["pagination_complete"] = False
        attestation["signature"]["payload_sha256"] = module._canonical_digest(attestation["signed_payload"])
        with self.assertRaisesRegex(module.AttestationError, "pagination-complete"):
            module.validate(attestation, profile, now)

    def test_rejects_missing_installation_owner_approval(self):
        profile, attestation, now = fixture()
        attestation["signed_payload"]["approvals"] = []
        attestation["signature"]["payload_sha256"] = module._canonical_digest(attestation["signed_payload"])
        with self.assertRaisesRegex(module.AttestationError, "installation-owner approval"):
            module.validate(attestation, profile, now)

    def test_rejects_expired_attestation(self):
        profile, attestation, now = fixture()
        with self.assertRaisesRegex(module.AttestationError, "expired"):
            module.validate(attestation, profile, datetime(2027, 1, 1, tzinfo=timezone.utc))

    def test_rejects_tampered_payload_digest(self):
        profile, attestation, now = fixture()
        attestation["signed_payload"]["installation"]["installation_id"] = 654321
        with self.assertRaisesRegex(module.AttestationError, "payload digest mismatch"):
            module.validate(attestation, profile, now)

    def test_rejects_naive_clock(self):
        profile, attestation, now = fixture()
        with self.assertRaisesRegex(module.AttestationError, "clock must include a timezone"):
            module.validate(attestation, profile, datetime(2026, 12, 8, 12, 0))

    def test_rejects_enabled_webhook_without_challenge(self):
        profile, attestation, now = fixture()
        attestation["signed_payload"]["observed_state"]["features"]["webhook"] = True
        attestation["signature"]["payload_sha256"] = module._canonical_digest(attestation["signed_payload"])
        with self.assertRaisesRegex(module.AttestationError, "webhook requires"):
            module.validate(attestation, profile, now)

    def test_rejects_permission_drift_even_when_reported_permissions_are_valid(self):
        profile, attestation, now = fixture()
        attestation["signed_payload"]["observed_state"]["permissions"]["contents"] = "write"
        attestation["signature"]["payload_sha256"] = module._canonical_digest(attestation["signed_payload"])
        with self.assertRaisesRegex(module.AttestationError, "permissions drift"):
            module.validate(attestation, profile, now)

    def test_rejects_event_drift(self):
        profile, attestation, now = fixture()
        attestation["signed_payload"]["observed_state"]["events"] = ["push"]
        attestation["signature"]["payload_sha256"] = module._canonical_digest(attestation["signed_payload"])
        with self.assertRaisesRegex(module.AttestationError, "events drift"):
            module.validate(attestation, profile, now)

    def test_rejects_feature_drift(self):
        profile, attestation, now = fixture()
        attestation["signed_payload"]["observed_state"]["features"]["oauth"] = True
        attestation["signature"]["payload_sha256"] = module._canonical_digest(attestation["signed_payload"])
        with self.assertRaisesRegex(module.AttestationError, "feature flags drift"):
            module.validate(attestation, profile, now)



    def test_rejects_non_object_nested_profile_binding(self):
        profile, attestation, now = fixture()
        attestation["signed_payload"]["profile_binding"] = []
        with self.assertRaisesRegex(module.AttestationError, "profile_binding must be an object"):
            module.validate(attestation, profile, now)

    def test_rejects_non_object_nested_app_identity(self):
        profile, attestation, now = fixture()
        attestation["signed_payload"]["app_identity"] = "not-an-object"
        with self.assertRaisesRegex(module.AttestationError, "app_identity must be an object"):
            module.validate(attestation, profile, now)

    def test_rejects_non_object_evidence_subsection(self):
        profile, attestation, now = fixture()
        attestation["signed_payload"]["evidence"]["owner_identity"] = []
        with self.assertRaisesRegex(module.AttestationError, "owner_identity must be an object"):
            module.validate(attestation, profile, now)

    def test_rejects_non_object_observed_state(self):
        profile, attestation, now = fixture()
        attestation["signed_payload"]["observed_state"] = None
        with self.assertRaisesRegex(module.AttestationError, "observed_state must be an object"):
            module.validate(attestation, profile, now)

    def test_rejects_non_object_profile(self):
        _, attestation, now = fixture()
        with self.assertRaisesRegex(module.AttestationError, "profile must be an object"):
            module.validate(attestation, [], now)

    def test_rejects_non_finite_canonical_profile_values(self):
        profile, attestation, now = fixture()
        profile["unexpected_numeric"] = float("nan")
        attestation["signed_payload"]["profile_binding"]["profile_sha256"] = "0" * 64
        with self.assertRaisesRegex(module.AttestationError, "profile is not valid canonical JSON"):
            module.validate(attestation, profile, now)


    def test_rejects_non_string_permission_levels(self):
        profile, attestation, now = fixture()
        attestation["signed_payload"]["observed_state"]["permissions"]["contents"] = []
        with self.assertRaisesRegex(module.AttestationError, "permission level is invalid"):
            module.validate(attestation, profile, now)
