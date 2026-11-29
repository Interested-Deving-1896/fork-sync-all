import json
import unittest
from pathlib import Path

from jsonschema import Draft202012Validator, ValidationError


ROOT = Path(__file__).resolve().parents[1]
SCHEMA_PATH = ROOT / "contracts/dashboard-kde-union/capability-v1.schema.json"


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


class DashboardKdeUnionContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
        Draft202012Validator.check_schema(cls.schema)
        cls.validator = Draft202012Validator(cls.schema)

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
        with self.assertRaises(Exception):
            self.validator.validate(descriptor)

    def test_unknown_top_level_property_is_rejected(self):
        descriptor = valid_descriptor("kde-discover")
        descriptor["bearer_token"] = "must-not-be-present"
        with self.assertRaises(Exception):
            self.validator.validate(descriptor)


if __name__ == "__main__":
    unittest.main()
