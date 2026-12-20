#!/usr/bin/env python3
"""Offline conformance tests for FSA's UAAPI verifier result contract."""
import json
import pathlib
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "tests" / "fixtures"


def result_matches_request(request, result):
    return (
        result.get("schema_version") == "1.0.0"
        and result.get("authority_issue") == 1011
        and result.get("authorized") is True
        and result.get("decision_ref") == request.get("decision_ref")
        and result.get("operation_id") == request.get("operation_id")
        and result.get("input_digest") == request.get("input_digest")
        and result.get("expires_at") == request.get("expires_at")
        and isinstance(result.get("policy_revision"), str)
        and bool(result.get("policy_revision", "").strip())
    )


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
        self.assertTrue(result_matches_request(self.request, self.result))

    def test_digest_shape_is_sha256(self):
        self.assertRegex(self.result["input_digest"], r"^sha256:[a-f0-9]{64}$")

    def test_mismatched_operation_is_rejected(self):
        altered = dict(self.result, operation_id="other-operation")
        self.assertFalse(result_matches_request(self.request, altered))

    def test_mismatched_digest_is_rejected(self):
        altered = dict(self.result, input_digest="sha256:" + "b" * 64)
        self.assertFalse(result_matches_request(self.request, altered))

    def test_non_authoritative_fixture_is_not_live_evidence(self):
        self.assertIn("fixture-only:", self.result["decision_ref"])


if __name__ == "__main__":
    unittest.main()
