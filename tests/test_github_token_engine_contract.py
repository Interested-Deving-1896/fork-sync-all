from datetime import datetime, timezone
import unittest

from scripts.credential_adapters.github_token import (
    Capability,
    CapabilityState,
    Evidence,
    GitHubCredentialReference,
    GitHubCredentialType,
    LifecycleState,
    capability_matrix,
    classify_observation,
)


class GitHubTokenContractTests(unittest.TestCase):
    def setUp(self):
        self.evidence = Evidence(
            source="github-api",
            observed_at="2026-11-29T12:00:00Z",
            confidence="authoritative",
        )

    def test_preserves_native_credential_classes(self):
        self.assertEqual(
            {item.value for item in GitHubCredentialType},
            {
                "github_classic_pat",
                "github_fine_grained_pat",
                "github_app_private_key",
                "github_app_jwt",
                "github_app_installation_token",
                "github_actions_github_token",
                "github_oauth_token",
                "github_deploy_key",
            },
        )

    def test_public_record_contains_reference_not_secret(self):
        credential = GitHubCredentialReference(
            credential_ref="actions-secret://repo/SYNC_TOKEN",
            host="https://github.com",
            credential_type=GitHubCredentialType.CLASSIC_PAT,
            owner="service:fsa",
            consumers=("workflow:token-health",),
            permissions=("contents:read",),
            expires_at="2026-12-08T13:57:58Z",
            evidence=(self.evidence,),
        )
        record = credential.public_record()
        self.assertEqual(record["provider"], "github")
        self.assertNotIn("token", record)
        self.assertEqual(record["credential_type"], "github_classic_pat")

    def test_rejects_host_with_embedded_credentials(self):
        with self.assertRaises(ValueError):
            GitHubCredentialReference(
                credential_ref="secret://ref",
                host="https://user:password@github.com",
                credential_type=GitHubCredentialType.CLASSIC_PAT,
                owner="service:fsa",
            )

    def test_rejects_naive_timestamps(self):
        with self.assertRaises(ValueError):
            Evidence(source="test", observed_at="2026-11-29T12:00:00")

    def test_unknown_expiry_is_not_healthy(self):
        self.assertEqual(
            classify_observation(
                authenticated=True,
                expiry_known=False,
                expires_at=None,
                evidence_freshness="current",
            ),
            LifecycleState.UNKNOWN,
        )

    def test_stale_evidence_is_not_healthy(self):
        self.assertEqual(
            classify_observation(
                authenticated=True,
                expiry_known=True,
                expires_at="2027-12-01T00:00:00Z",
                evidence_freshness="stale",
            ),
            LifecycleState.UNKNOWN,
        )

    def test_invalid_authentication_is_invalid(self):
        self.assertEqual(
            classify_observation(
                authenticated=False,
                expiry_known=True,
                expires_at="2027-12-01T00:00:00Z",
                evidence_freshness="current",
            ),
            LifecycleState.INVALID,
        )


    def test_expired_credential_is_not_reported_as_merely_expiring(self):
        self.assertEqual(
            classify_observation(
                authenticated=True,
                expiry_known=True,
                expires_at="2026-11-28T00:00:00Z",
                evidence_freshness="current",
                now=datetime(2026, 11, 29, tzinfo=timezone.utc),
            ),
            LifecycleState.EXPIRED,
        )

    def test_expiry_within_warning_window_is_expiring(self):
        self.assertEqual(
            classify_observation(
                authenticated=True,
                expiry_known=True,
                expires_at="2026-12-10T00:00:00Z",
                evidence_freshness="current",
                now=datetime(2026, 11, 29, tzinfo=timezone.utc),
            ),
            LifecycleState.EXPIRING,
        )

    def test_supported_capability_requires_evidence(self):
        with self.assertRaises(ValueError):
            Capability("create_installation_token", CapabilityState.SUPPORTED)

    def test_capability_matrix_preserves_unknown(self):
        matrix = capability_matrix(
            (
                Capability("read_metadata", CapabilityState.SUPPORTED, (self.evidence,)),
                Capability("create_pat", CapabilityState.UNSUPPORTED),
                Capability("revoke_app_key", CapabilityState.UNKNOWN),
            )
        )
        self.assertEqual(matrix["read_metadata"], "supported")
        self.assertEqual(matrix["create_pat"], "unsupported")
        self.assertEqual(matrix["revoke_app_key"], "unknown")

    def test_rotation_workflow_does_not_accept_or_resolve_secret_values(self):
        from pathlib import Path

        workflow = (
            Path(__file__).resolve().parents[1]
            / ".github"
            / "workflows"
            / "rotate-token.yml"
        ).read_text(encoding="utf-8")
        self.assertNotIn("token_value:", workflow)
        self.assertNotIn("inputs.", workflow)
        self.assertNotIn("secrets.", workflow)
        self.assertIn("exit 1", workflow)


if __name__ == "__main__":
    unittest.main()
