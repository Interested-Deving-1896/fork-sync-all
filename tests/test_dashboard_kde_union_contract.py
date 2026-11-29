import json
import unittest
from pathlib import Path

from jsonschema import Draft202012Validator, FormatChecker, ValidationError


ROOT = Path(__file__).resolve().parents[1]
SCHEMA_PATH = ROOT / "contracts/dashboard-kde-union/capability-v1.schema.json"
ENVELOPE_SCHEMA_PATH = ROOT / "contracts/dashboard-kde-union/operation-envelope-v1.schema.json"


def valid_descriptor(owner_product: str) -> dict:
    owner_prefix = {
        "fsa-dashboard": "fsa.dashboard",
        "kde-union": "kde.union",
        "github-store": "github.store",
        "kde-discover": "kde.discover",
        "bdfs": "bdfs.web-platform",
        "unknown-provider": "unknown.provider",
    }[owner_product]
    return {
        "contract_version": "1.0.0",
        "capability_id": f"{owner_prefix}.catalog.discover",
        "owner": {
            "engine_id": f"{owner_prefix}.catalog",
            "product": owner_product,
            "source_ref": "sha256:" + "a" * 64,
        },
        "name": "Catalog discovery",
        "version": "1.0.0",
        "direction": "dashboard-to-union",
        "interaction": "read-only",
        "availability": "available",
        "supported_surfaces": ["api", "qml"],
        "supported_form_factors": ["desktop", "mobile"],
        "operations": [
            {
                "operation_id": f"{owner_prefix}.catalog.search",
                "name": "Search catalog",
                "interaction": "read-only",
                "input_schema": {
                    "type": "object",
                    "properties": {"query": {"type": "string"}},
                    "additionalProperties": False,
                },
                "authorization": {
                    "gate": "fsa.global-authorization-gate",
                    "required": False,
                },
            }
        ],
    }


def valid_operation_envelope() -> dict:
    return {
        "contract_version": "1.0.0",
        "request_id": "c2f4f35e-8a1a-4b9c-ae41-7c50c1e0d113",
        "correlation_id": "5d92f4d8-58f7-4a1d-9b3e-1a5f4a6d9b20",
        "capability_id": "fsa.dashboard.catalog.discover",
        "operation_id": "fsa.dashboard.catalog.search",
        "owner": {"engine_id": "fsa.dashboard.catalog", "product": "fsa-dashboard"},
        "interaction": "read-only",
        "target": {"resource_type": "repository", "resource_id": "owner/repository"},
        "input": {"query": "fork-sync-all"},
        "created_at": "2026-11-29T10:00:00Z",
        "expires_at": "2026-11-29T10:05:00Z",
        "execution_mode": "preview",
        "authorization": {
            "gate": "fsa.global-authorization-gate",
            "required": False,
            "decision": "not-required",
        },
    }


class DashboardKdeUnionContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
        Draft202012Validator.check_schema(cls.schema)
        cls.validator = Draft202012Validator(cls.schema)

        cls.envelope_schema = json.loads(ENVELOPE_SCHEMA_PATH.read_text(encoding="utf-8"))
        Draft202012Validator.check_schema(cls.envelope_schema)
        cls.envelope_validator = Draft202012Validator(
            cls.envelope_schema, format_checker=FormatChecker()
        )

    def test_fsa_dashboard_owner_is_valid(self):
        self.validator.validate(valid_descriptor("fsa-dashboard"))

    def test_kde_union_owner_is_valid(self):
        self.validator.validate(valid_descriptor("kde-union"))

    def test_github_store_provider_owner_is_valid(self):
        self.validator.validate(valid_descriptor("github-store"))

    def test_kde_discover_provider_owner_is_valid(self):
        self.validator.validate(valid_descriptor("kde-discover"))

    def test_bdfs_owned_pwa_resource_is_valid(self):
        descriptor = valid_descriptor("bdfs")
        descriptor["capability_id"] = "bdfs.web-platform.pwa.inspect"
        descriptor["owner"]["engine_id"] = "bdfs.web-platform"
        descriptor["owner"]["source_ref"] = "https://github.com/Interested-Deving-1896/btrfs-dwarfs-framework/issues/89"
        descriptor["name"] = "PWA capability inspection"
        descriptor["resource_type"] = "pwa"
        self.validator.validate(descriptor)

    def test_unknown_resource_type_is_rejected(self):
        descriptor = valid_descriptor("bdfs")
        descriptor["resource_type"] = "native-apk-pwa"
        with self.assertRaises(ValidationError):
            self.validator.validate(descriptor)

    def test_unknown_owner_is_rejected(self):
        descriptor = valid_descriptor("unknown-provider")
        with self.assertRaises(ValidationError):
            self.validator.validate(descriptor)

    def test_mutation_without_global_authorization_is_rejected(self):
        descriptor = valid_descriptor("github-store")
        descriptor["interaction"] = "mutation"
        descriptor["operations"][0]["interaction"] = "mutation"
        descriptor["operations"][0]["authorization"]["required"] = False
        with self.assertRaises(ValidationError):
            self.validator.validate(descriptor)

    def test_unknown_top_level_property_is_rejected(self):
        descriptor = valid_descriptor("kde-discover")
        descriptor["bearer_token"] = "must-not-be-present"
        with self.assertRaises(ValidationError):
            self.validator.validate(descriptor)

    def test_read_only_preview_envelope_is_valid(self):
        self.envelope_validator.validate(valid_operation_envelope())

    def test_approved_mutation_execution_requires_plan_and_idempotency(self):
        envelope = valid_operation_envelope()
        envelope["interaction"] = "mutation"
        envelope["execution_mode"] = "execute"
        envelope["idempotency_key"] = "operation-key-2026-11-29"
        envelope["authorization"] = {
            "gate": "fsa.global-authorization-gate",
            "required": True,
            "decision": "approved",
            "decision_ref": "authz-decision-123",
            "plan_digest": "sha256:" + "b" * 64,
        }
        self.envelope_validator.validate(envelope)

    def test_mutation_execution_without_approval_is_rejected(self):
        envelope = valid_operation_envelope()
        envelope["interaction"] = "mutation"
        envelope["execution_mode"] = "execute"
        envelope["idempotency_key"] = "operation-key-2026-11-29"
        envelope["authorization"] = {
            "gate": "fsa.global-authorization-gate",
            "required": True,
            "decision": "denied",
        }
        with self.assertRaises(ValidationError):
            self.envelope_validator.validate(envelope)

    def test_mutation_execution_without_idempotency_is_rejected(self):
        envelope = valid_operation_envelope()
        envelope["interaction"] = "mutation"
        envelope["execution_mode"] = "execute"
        envelope["authorization"] = {
            "gate": "fsa.global-authorization-gate",
            "required": True,
            "decision": "approved",
            "decision_ref": "authz-decision-123",
            "plan_digest": "sha256:" + "b" * 64,
        }
        with self.assertRaises(ValidationError):
            self.envelope_validator.validate(envelope)

    def test_envelope_rejects_client_supplied_secret_fields(self):
        envelope = valid_operation_envelope()
        envelope["access_token"] = "must-not-be-present"
        with self.assertRaises(ValidationError):
            self.envelope_validator.validate(envelope)


if __name__ == "__main__":
    unittest.main()
