import json
import unittest
from pathlib import Path

from fsa_assurance.pinned_actions import assess_action_reference

ROOT = Path(__file__).resolve().parents[1]
SCHEMAS = ROOT / "schemas"


class ProductionAssuranceContractTests(unittest.TestCase):
    def load(self, name):
        schema = json.loads((SCHEMAS / name).read_text(encoding="utf-8"))
        self.assertEqual(schema["$schema"], "https://json-schema.org/draft/2020-12/schema")
        self.assertIs(schema["additionalProperties"], False)
        return schema

    def test_pinned_action_schema_binds_source_and_reports_mutability(self):
        schema = self.load("pinned-action-assessment-v1.schema.json")
        self.assertIn("source_workflow_commit", schema["required"])
        self.assertIn("unpinned", schema["$defs"]["finding"]["properties"]["status"]["enum"])

    def test_production_assessment_never_authorizes_activation(self):
        schema = self.load("production-enforcement-assessment-v1.schema.json")
        self.assertEqual(schema["properties"]["protected_action_permitted"]["const"], False)
        self.assertEqual(schema["properties"]["authorization"]["properties"]["authority"]["const"],
                         "global-authorization-gate-1011")
        self.assertIn("considering", schema["properties"]["stage"]["enum"])

    def test_lifecycle_contract_reuses_global_authorization_gate(self):
        schema = self.load("lifecycle-orchestration-run-v1.schema.json")
        self.assertEqual(schema["properties"]["authorization_authority"]["const"],
                         "global-authorization-gate-1011")
        self.assertEqual(schema["properties"]["protected_action_permitted"]["const"], False)

    def test_provider_contract_preserves_unsupported_and_unavailable(self):
        schema = self.load("provider-capability-observation-v1.schema.json")
        states = schema["properties"]["capabilities"]["items"]["properties"]["status"]["enum"]
        self.assertIn("unsupported", states)
        self.assertIn("unavailable", states)
        self.assertEqual(schema["properties"]["redacted"]["const"], True)

    def test_github_action_requires_full_commit_sha(self):
        pinned = assess_action_reference("actions/checkout@0123456789abcdef0123456789abcdef01234567")
        self.assertEqual(pinned["status"], "pinned")
        self.assertEqual(assess_action_reference("actions/checkout@v4")["status"], "unpinned")
        self.assertEqual(assess_action_reference("actions/checkout@0123456")["status"], "unpinned")

    def test_container_action_requires_digest(self):
        pinned = assess_action_reference("docker://ghcr.io/example/action@sha256:" + "a" * 64)
        self.assertEqual(pinned["status"], "pinned")
        self.assertEqual(assess_action_reference("docker://ghcr.io/example/action:latest")["status"], "unpinned")

    def test_local_action_requires_source_inspection(self):
        result = assess_action_reference("./.github/actions/build")
        self.assertEqual(result["kind"], "local_action")
        self.assertEqual(result["status"], "unverified")

    def test_malformed_references_fail_closed(self):
        self.assertEqual(assess_action_reference("actions/checkout")["status"], "invalid")
        self.assertEqual(assess_action_reference(" actions/checkout@v4")["status"], "invalid")
        self.assertEqual(assess_action_reference("actions/checkout@0123456789ABCDEF0123456789ABCDEF01234567")["status"], "unpinned")
        self.assertEqual(assess_action_reference("owner/repo@v1@v2")["status"], "invalid")
        self.assertEqual(assess_action_reference(None)["status"], "invalid")


if __name__ == "__main__":
    unittest.main()
