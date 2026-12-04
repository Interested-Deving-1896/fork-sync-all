import copy
import importlib.util
import pathlib
import unittest

MODULE = pathlib.Path(__file__).resolve().parents[1] / "scripts" / "agnostic-git-audit.py"
spec = importlib.util.spec_from_file_location("agnostic_git_audit", MODULE)
audit_module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(audit_module)

SHA_A = "a" * 40
SHA_B = "b" * 40
SHA_C = "c" * 40


def fixture():
    return {
        "schema_version": "1.0",
        "scan_id": "offline-fixture-001",
        "collected_at": "2026-12-04T12:00:00-07:00",
        "source_revision": SHA_A,
        "providers": [
            {"provider_id": "github-main", "provider_type": "github", "host": "https://github.com",
             "coverage": {"pages_fetched": 2, "pages_expected": 2, "complete": True, "errors": []}},
            {"provider_id": "gitlab-main", "provider_type": "gitlab", "host": "https://gitlab.com",
             "coverage": {"pages_fetched": 1, "pages_expected": 1, "complete": True, "errors": []}},
        ],
        "repositories": [
            {"repository_id": "gh:owner/repo", "provider_id": "github-main", "role": "canonical",
             "accessible": True, "head_sha": SHA_B, "snapshot_revision": SHA_A},
            {"repository_id": "gl:group/repo", "provider_id": "gitlab-main", "role": "mirror",
             "canonical_id": "gh:owner/repo", "accessible": True, "head_sha": SHA_C, "snapshot_revision": SHA_A},
        ],
        "edges": [{"edge_id": "canonical-to-gitlab", "source_id": "gh:owner/repo",
                   "target_id": "gl:group/repo", "policy_id": "review-before-sync"}],
    }


class AuditTests(unittest.TestCase):
    def test_divergence_is_not_misreported_as_ahead_or_behind(self):
        result = audit_module.audit(fixture())
        self.assertEqual(result["findings"][0]["kind"], "revision_divergence")
        self.assertIn("Ancestry", result["findings"][0]["detail"])
        self.assertEqual(result["remediation_plans"][0]["status"], "blocked")
        self.assertFalse(result["remediation_plans"][0]["executable"])

    def test_equal_heads_are_same_revision(self):
        data = fixture()
        data["repositories"][1]["head_sha"] = SHA_B
        result = audit_module.audit(data)
        self.assertEqual(result["findings"][0]["kind"], "same_revision")
        self.assertEqual(result["remediation_plans"], [])

    def test_incomplete_pagination_blocks_parity_claim(self):
        data = fixture()
        data["providers"][1]["coverage"].update({"pages_fetched": 1, "pages_expected": 3, "complete": False})
        result = audit_module.audit(data)
        self.assertEqual(result["findings"][0]["kind"], "incomplete_evidence")
        self.assertEqual(result["remediation_plans"][0]["status"], "blocked")

    def test_coverage_cannot_claim_complete_with_missing_pages(self):
        data = fixture()
        data["providers"][1]["coverage"].update({"pages_fetched": 1, "pages_expected": 3, "complete": True})
        with self.assertRaises(audit_module.EvidenceError):
            audit_module.audit(data)

    def test_inaccessible_repository_is_unknown_not_clean(self):
        data = fixture()
        data["repositories"][1]["accessible"] = False
        result = audit_module.audit(data)
        self.assertEqual(result["findings"][0]["kind"], "inaccessible_repository")

    def test_secret_fields_are_rejected(self):
        data = fixture()
        data["providers"][0]["access_token"] = "do-not-accept"
        with self.assertRaises(audit_module.EvidenceError):
            audit_module.audit(data)

    def test_credential_reference_is_allowed_without_secret_value(self):
        data = fixture()
        data["providers"][0]["credential_ref"] = "github-actions:READ_ONLY_AUDIT"
        self.assertEqual(audit_module.audit(data)["authorization"]["default"], "deny")

    def test_host_userinfo_and_non_https_are_rejected(self):
        for host in ("https://user:password@example.com", "http://example.com"):
            data = fixture()
            data["providers"][0]["host"] = host
            with self.subTest(host=host), self.assertRaises(audit_module.EvidenceError):
                audit_module.audit(data)

    def test_duplicate_repository_identity_is_rejected(self):
        data = fixture()
        data["repositories"].append(copy.deepcopy(data["repositories"][0]))
        with self.assertRaises(audit_module.EvidenceError):
            audit_module.audit(data)

    def test_output_is_deterministic_and_has_no_side_effects(self):
        data = fixture()
        self.assertEqual(audit_module.audit(data), audit_module.audit(data))
        self.assertEqual(audit_module.audit(data)["side_effects"], [])


if __name__ == "__main__":
    unittest.main()
