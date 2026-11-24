"""Safety invariants for the initial Fleet Engine contract."""

import json
from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / "config" / "fleet-engine.json"
SCHEMA = ROOT / "schema" / "fleet-engine.schema.json"


class FleetEngineContractTests(unittest.TestCase):
    def setUp(self):
        self.config = json.loads(CONFIG.read_text(encoding="utf-8"))
        self.schema = json.loads(SCHEMA.read_text(encoding="utf-8"))

    def test_contract_is_versioned_and_audit_only(self):
        self.assertEqual(self.config["schema_version"], 1)
        self.assertEqual(self.config["mode"], "audit-only")
        self.assertEqual(self.schema["$schema"], "https://json-schema.org/draft/2020-12/schema")

    def test_default_policy_fails_closed(self):
        policy = self.config["policy"]
        self.assertEqual(policy["default_disposition"], "unresolved")
        self.assertEqual(policy["default_write_authority"], "none")
        self.assertIs(policy["registry_membership_grants_write"], False)
        self.assertEqual(policy["unknown_operation"], "deny")
        self.assertEqual(policy["protected_or_conflicted_write"], "deny")

    def test_inventory_starts_empty_without_implied_targets(self):
        self.assertEqual(self.config["repositories"], [])

    def test_source_dimensions_are_explicit_and_separate(self):
        sources = {item["id"]: item for item in self.config["sources"]}
        self.assertEqual(sources["template-consumers"]["authoritative_for"], ["template-membership"])
        self.assertEqual(sources["registered-imports"]["authoritative_for"], ["import-provenance"])
        self.assertEqual(sources["live-chain-manifest"]["authoritative_for"], ["mirror-role"])
        self.assertEqual(sources["readme-subsystem"]["authoritative_for"], ["readme-ownership", "artifact-ownership"])
        self.assertEqual(sources["gitlab-subgroups"]["authoritative_for"], ["placement"])
        self.assertIn("fall back", sources["gitlab-subgroups"]["meaning"])

    def test_profile_chain_content_owner_is_not_redefined(self):
        readme = next(item for item in self.config["sources"] if item["id"] == "readme-subsystem")
        self.assertIn("artifact ownership", readme["meaning"])
        self.assertIn("does not independently establish", self.config["sources"][0]["meaning"])


if __name__ == "__main__":
    unittest.main()
