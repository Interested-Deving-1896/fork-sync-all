"""Contract-level safety checks for the operational event envelope."""
import json
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
SCHEMA = ROOT / "schema" / "operational-event.schema.json"
RUNNER_STATUS = ROOT / "scripts" / "runner-status.sh"

class OperationalEventContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.schema = json.loads(SCHEMA.read_text(encoding="utf-8"))

    def test_schema_is_versioned_and_closed(self):
        self.assertEqual(self.schema["$schema"], "https://json-schema.org/draft/2020-12/schema")
        self.assertEqual(self.schema["properties"]["schema_version"], {"const": 1})
        self.assertIs(self.schema["additionalProperties"], False)

    def test_unknown_and_stale_are_first_class_states(self):
        self.assertIn("unknown", self.schema["properties"]["status"]["enum"])
        self.assertIn("unknown", self.schema["$defs"]["freshness"]["properties"]["state"]["enum"])
        self.assertIn("stale", self.schema["$defs"]["freshness"]["properties"]["state"]["enum"])
        self.assertIn("unavailable", self.schema["$defs"]["completeness"]["properties"]["state"]["enum"])

    def test_event_requires_provenance_and_collection_quality(self):
        for field in ("source", "observed_at", "status", "freshness", "completeness", "evidence"):
            self.assertIn(field, self.schema["required"])
        self.assertEqual(self.schema["$defs"]["source"]["required"], ["engine", "provider", "collector"])

    def test_ad_hoc_contract_carries_typed_mode_and_authorization_reference(self):
        adhoc = self.schema["$defs"]["adhoc"]
        self.assertEqual(adhoc["required"], ["request_id", "operation_type", "mode"])
        self.assertEqual(adhoc["properties"]["mode"]["enum"], ["inspect", "plan", "execute"])
        self.assertIn("authorization_reference", adhoc["properties"])

    def test_connectivity_never_defaults_to_online(self):
        connectivity = self.schema["$defs"]["connectivity"]
        self.assertEqual(connectivity["properties"]["state"]["enum"], ["unknown", "online", "offline", "degraded"])
        self.assertIn("state", connectivity["required"])

    def test_runner_monitor_does_not_claim_health_when_collection_is_skipped(self):
        script = RUNNER_STATUS.read_text(encoding="utf-8")
        quota_block = script.split('if [[ "$remaining" -lt "$MIN_QUOTA" ]]; then', 1)[1].split("\nfi", 1)[0]
        unavailable_block = script.split('if [[ "$probe_code" != "200" ]]; then', 1)[1].split("\nfi", 1)[0]
        for block in (quota_block, unavailable_block):
            self.assertIn('echo "healthy=false"', block)
            self.assertIn('echo "health_state=unknown"', block)
            self.assertNotIn('echo "healthy=true"', block)

    def test_no_secret_or_arbitrary_command_fields_are_defined(self):
        serialized = json.dumps(self.schema).lower()
        for forbidden in ("access_token", "refresh_token", "password", "shell_command", "raw_prompt"):
            self.assertNotIn(forbidden, serialized)

if __name__ == "__main__":
    unittest.main()
