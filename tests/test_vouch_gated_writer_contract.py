from __future__ import annotations

import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCHEMA_DIR = ROOT / "schemas"
DOC = (ROOT / "DOCS/security/vouch-constrained-intake-gated-writer.md").read_text(encoding="utf-8")
INTAKE = json.loads((SCHEMA_DIR / "vouch-intake-request.schema.json").read_text(encoding="utf-8"))
DECISION = json.loads((SCHEMA_DIR / "vouch-authorization-decision.schema.json").read_text(encoding="utf-8"))


class VouchGatedWriterContractTests(unittest.TestCase):
    def test_contracts_are_closed_and_versioned(self):
        self.assertEqual(INTAKE["$schema"], "https://json-schema.org/draft/2020-12/schema")
        self.assertEqual(INTAKE["properties"]["schema_version"]["const"], 1)
        self.assertFalse(INTAKE["additionalProperties"])
        self.assertFalse(INTAKE["properties"]["requester"]["additionalProperties"])
        self.assertFalse(INTAKE["properties"]["requested_entry"]["additionalProperties"])
        self.assertEqual(DECISION["properties"]["schema_version"]["const"], 1)
        self.assertFalse(DECISION["additionalProperties"])

    def test_intake_cannot_select_target_or_authorization(self):
        forbidden = {"approval", "approved", "decision", "signature", "repository", "target_ref",
                     "branch", "credential", "token", "workflow", "command", "script", "output_path"}
        properties = set(INTAKE["properties"])
        self.assertTrue(forbidden.isdisjoint(properties))
        self.assertEqual(INTAKE["properties"]["consent"]["const"], True)

    def test_decision_is_bound_to_exact_request_plan_and_target(self):
        binding = DECISION["properties"]["binding"]
        self.assertEqual(binding["properties"]["repository"]["const"],
                         "Interested-Deving-1896/fork-sync-all")
        self.assertEqual(binding["properties"]["target_ref"]["const"], "refs/heads/main")
        self.assertEqual(binding["properties"]["operation"]["const"], "create_registry_pull_request")
        self.assertIn("request_sha256", binding["required"])
        self.assertIn("plan_sha256", binding["required"])
        self.assertIn("expected_base_sha", binding["required"])

    def test_decision_has_expiry_nonce_reviewer_and_pinned_algorithm_field(self):
        required = set(DECISION["required"])
        self.assertTrue({"nonce", "issued_at", "expires_at", "reviewer", "signature"} <= required)
        self.assertEqual(DECISION["properties"]["signature"]["properties"]["algorithm"]["enum"], ["Ed25519"])

    def test_contract_documents_fail_closed_and_pr_only_publication(self):
        for phrase in ("fails closed", "not a pass", "never a direct write to main",
                       "compare-and-swap", "consumed-decision ledger",
                       "JSON Schema validation is not cryptographic signature verification",
                       "Separate activation authorization"):
            self.assertIn(phrase, DOC)

    def test_live_writer_and_credentials_are_explicitly_out_of_scope(self):
        for phrase in ("does not change vouch-onboard.yml", "does not enable public self-service",
                       "existing manual/scheduled writer remains a known residual risk"):
            self.assertIn(phrase, DOC)


if __name__ == "__main__":
    unittest.main()
