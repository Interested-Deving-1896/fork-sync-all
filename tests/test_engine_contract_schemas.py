import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCHEMA_DIR = ROOT / "schemas"


class EngineeringAssuranceSchemaTests(unittest.TestCase):
    def load_schema(self, name):
        schema = json.loads((SCHEMA_DIR / name).read_text(encoding="utf-8"))
        self.assertEqual(schema["$schema"], "https://json-schema.org/draft/2020-12/schema")
        self.assertIn("required", schema)
        self.assertIs(schema["additionalProperties"], False)
        return schema

    def test_architectural_proposal_contract_is_versioned(self):
        schema = self.load_schema("architectural-proposal-v1.schema.json")
        self.assertIn("assumptions", schema["required"])
        self.assertIn("unresolved_questions", schema["required"])

    def test_review_packet_binds_exact_commits_and_independent_review(self):
        schema = self.load_schema("implementation-review-packet-v1.schema.json")
        self.assertEqual(schema["properties"]["review"]["properties"]["independent"]["const"], True)
        self.assertIn("base_commit", schema["required"])
        self.assertIn("head_commit", schema["required"])

    def test_evidence_contract_distinguishes_skipped_from_success(self):
        schema = self.load_schema("integration-evidence-v1.schema.json")
        states = schema["$defs"]["observation"]["properties"]["status"]["enum"]
        self.assertIn("skipped", states)
        self.assertIn("success", states)
        self.assertIn("unavailable", states)
        self.assertIn("readiness", schema["required"])


    def test_umbrella_assurance_record_is_non_authoritative(self):
        schema = self.load_schema("engineering-assurance-record-v1.schema.json")
        self.assertEqual(schema["properties"]["protected_action_permitted"]["const"], False)
        self.assertEqual(
            schema["properties"]["authorization"]["properties"]["authority"]["const"],
            "global-authorization-gate-1011",
        )
        self.assertIn("lifecycle", schema["required"])
        self.assertIn("readiness", schema["required"])
        self.assertIn("artifacts", schema["required"])

    def test_umbrella_record_binds_source_to_immutable_commits(self):
        schema = self.load_schema("engineering-assurance-record-v1.schema.json")
        commit = schema["$defs"]["commit"]
        self.assertEqual(commit["pattern"], "^[0-9a-f]{40}$")
        self.assertIn("base_commit", schema["properties"]["source"]["required"])

if __name__ == "__main__":
    unittest.main()
