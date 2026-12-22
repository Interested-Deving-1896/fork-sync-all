import unittest

from scripts.agnostic_vault_engine import VaultManifestError, build_plan, validate_descriptor


def descriptor(**overrides):
    value = {
        "schema_version": "1.0",
        "vault_id": "zerovault",
        "display_name": "ZeroVault",
        "kind": "encrypted_file",
        "provider": "local",
        "repository_url": "https://github.com/Interested-Deving-1896/ZeroVault",
        "default_branch": "main",
        "source_sha": None,
        "license_status": "declared_unverified",
        "trust_state": "unreviewed",
        "capabilities": ["file_encrypt", "metadata_inspection"],
        "enabled": False,
    }
    value.update(overrides)
    return value


class VaultEngineTests(unittest.TestCase):
    def test_valid_unreviewed_descriptor_is_metadata_only(self):
        plan = build_plan([descriptor()], inventory_complete=True)
        self.assertEqual(plan["mode"], "offline_read_only")
        self.assertEqual(plan["records"][0]["qualification"], "blocked")
        self.assertEqual(plan["side_effects"], [])
        self.assertEqual(len(plan["plan_sha256"]), 64)

    def test_plan_is_deterministic_and_order_independent(self):
        a = descriptor()
        b = descriptor(vault_id="code-vault", kind="snippet", display_name="Code Vault")
        self.assertEqual(build_plan([a, b], inventory_complete=True),
                         build_plan([b, a], inventory_complete=True))

    def test_incomplete_inventory_is_not_promoted(self):
        plan = build_plan([descriptor()], inventory_complete=False)
        self.assertEqual(plan["status"], "incomplete")

    def test_duplicate_ids_fail_closed(self):
        with self.assertRaises(VaultManifestError):
            build_plan([descriptor(), descriptor()], inventory_complete=True)

    def test_secret_bearing_fields_are_rejected(self):
        with self.assertRaises(VaultManifestError):
            validate_descriptor(descriptor(api_token="not-a-real-token"))

    def test_activation_is_rejected(self):
        with self.assertRaises(VaultManifestError):
            validate_descriptor(descriptor(enabled=True))

    def test_bad_sha_is_rejected(self):
        with self.assertRaises(VaultManifestError):
            validate_descriptor(descriptor(source_sha="not-a-git-sha"))

    def test_qualified_requires_pinned_source_and_verified_license(self):
        with self.assertRaises(VaultManifestError):
            validate_descriptor(descriptor(trust_state="adapter_ready"))

    def test_unknown_kind_is_rejected(self):
        with self.assertRaises(VaultManifestError):
            validate_descriptor(descriptor(kind="generic_secret_store"))

    def test_key_recovery_is_a_distinct_non_storage_class(self):
        item = descriptor(kind="key_recovery", vault_id="fuzzy-encryption")
        plan = build_plan([item], inventory_complete=False)
        self.assertEqual(plan["records"][0]["kind"], "key_recovery")
        self.assertFalse(plan["records"][0]["enabled"])
        self.assertEqual(plan["side_effects"], [])

    def test_credential_vault_is_classified_without_credential_access(self):
        item = descriptor(kind="credential_vault", vault_id="proton-drive-cli")
        plan = build_plan([item], inventory_complete=False)
        self.assertEqual(plan["records"][0]["kind"], "credential_vault")
        self.assertFalse(plan["records"][0]["enabled"])
        self.assertEqual(plan["side_effects"], [])

    def test_unknown_fields_are_rejected(self):
        with self.assertRaises(VaultManifestError):
            validate_descriptor(descriptor(unreviewed_metadata="unexpected"))

    def test_wrong_types_and_unhashable_enum_values_fail_closed(self):
        for change in ({"kind": []}, {"trust_state": {}}, {"license_status": []}, {"vault_id": 123}):
            with self.subTest(change=change), self.assertRaises(VaultManifestError):
                validate_descriptor(descriptor(**change))

    def test_duplicate_or_empty_capabilities_are_rejected(self):
        for capabilities in (["read", "read"], [""]):
            with self.subTest(capabilities=capabilities), self.assertRaises(VaultManifestError):
                validate_descriptor(descriptor(capabilities=capabilities))

    def test_non_boolean_inventory_complete_is_rejected(self):
        with self.assertRaises(VaultManifestError):
            build_plan([descriptor()], inventory_complete="yes")


if __name__ == "__main__":
    unittest.main()
