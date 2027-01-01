import json
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
POLICY = ROOT / "config" / "platform-reliability-policy.json"
SCHEMA = ROOT / "schemas" / "platform-reliability-policy.schema.json"


class PlatformReliabilityPolicyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.policy = json.loads(POLICY.read_text(encoding="utf-8"))
        cls.schema = json.loads(SCHEMA.read_text(encoding="utf-8"))

    def test_policy_is_observe_only_and_fail_closed(self):
        self.assertEqual(self.policy["mode"], "observe_only")
        self.assertEqual(self.policy["unknown_state"], "fail_closed")
        self.assertTrue(self.policy["remediation"]["dry_run_default"])
        self.assertTrue(self.policy["remediation"]["require_action_specific_authorization"])

    def test_provider_mutations_are_disabled_by_default(self):
        remediation = self.policy["remediation"]
        for key in (
            "allow_automatic_dispatch",
            "allow_automatic_cancellation",
            "allow_runner_reassignment",
            "allow_runner_creation",
            "allow_quota_or_billing_changes",
            "allow_credential_changes",
            "allow_branch_or_mirror_writes",
        ):
            self.assertIs(remediation[key], False, key)

    def test_api_and_compute_quota_are_distinct_resources(self):
        gitlab = self.policy["platforms"]["gitlab_ci"]["resources"]
        self.assertIn("api_per_minute", gitlab)
        self.assertIn("ci_compute_minutes", gitlab)
        self.assertNotIn("ci_compute_minutes", self.policy["platforms"]["gitlab_enhanced"]["resources"])

    def test_gitlab_enhanced_is_integration_candidate_not_live_bypass(self):
        enhanced = self.policy["platforms"]["gitlab_enhanced"]
        self.assertEqual(enhanced["adapter_status"], "integration_candidate")
        self.assertIn("runner_capacity", enhanced["resources"])
        self.assertFalse(self.policy["remediation"]["allow_runner_reassignment"])

    def test_retry_is_bounded_and_loop_guarded(self):
        retry = self.policy["retry"]
        self.assertEqual(retry["maximum_attempts"], 3)
        self.assertTrue(retry["honor_retry_after"])
        self.assertTrue(retry["honor_reset_timestamp"])
        self.assertTrue(retry["exponential_backoff"])
        self.assertTrue(retry["jitter"])
        self.assertTrue(retry["loop_guard"])

    def test_incident_resolution_requires_fresh_evidence(self):
        incident = self.policy["incident"]
        self.assertIn("blocked", incident["states"])
        self.assertIn("unknown", incident["states"])
        self.assertTrue(incident["resolution_requires_fresh_health_observation"])
        self.assertIn("source_reference", incident["required_evidence"])

    def test_schema_pins_write_authorization_and_dry_run(self):
        props = self.schema["properties"]
        self.assertEqual(props["unknown_state"]["const"], "fail_closed")
        remediation = props["remediation"]["properties"]
        self.assertIs(remediation["dry_run_default"]["const"], True)
        self.assertIs(remediation["allow_automatic_dispatch"]["const"], False)
        self.assertIs(remediation["require_action_specific_authorization"]["const"], True)


if __name__ == "__main__":
    unittest.main()
