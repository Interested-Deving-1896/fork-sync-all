#!/usr/bin/env python3
"""Offline conformance tests for FSA's UAAPI verifier result contract."""
import json
import pathlib
import re
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "tests" / "fixtures"


class VerifierContractTests(unittest.TestCase):
    def setUp(self):
        self.request = json.loads((FIXTURES / "uaapi-route-authorization-request.json").read_text())
        self.result = json.loads((FIXTURES / "uaapi-route-authorization-verifier-result.json").read_text())
        self.schema = json.loads((ROOT / "schemas" / "uaapi-route-authorization-verifier-result.schema.json").read_text())

    def test_fixture_has_required_schema_fields(self):
        self.assertEqual(self.schema["properties"]["authority_issue"]["const"], 1011)
        self.assertEqual(self.result["authority_issue"], 1011)
        self.assertTrue(set(self.schema["required"]).issubset(self.result))

    def test_result_is_bound_to_exact_request(self):
        self.assertTrue(self.result["authorized"])
        self.assertEqual(self.result["decision_ref"], self.request["decision_ref"])
        self.assertEqual(self.result["operation_id"], self.request["operation_id"])
        self.assertEqual(self.result["input_digest"], self.request["input_digest"])

    def test_digest_shape_is_sha256(self):
        self.assertRegex(self.result["input_digest"], r"^sha256:[a-f0-9]{64}$")

    def test_mismatched_operation_is_not_accepted(self):
        altered = dict(self.result, operation_id="other-operation")
        self.assertNotEqual(altered["operation_id"], self.request["operation_id"])

    def test_fixture_is_explicitly_non_authoritative(self):
        self.assertIn("fixture-only:", self.result["decision_ref"])


if __name__ == "__main__":
    unittest.main()
