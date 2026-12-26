"""Tests for the offline immutable-identity evaluator."""
from __future__ import annotations

import unittest

from scripts.identity_align import evaluate


def record(canonical_id: str, **extra):
    value = {
        "schema_version": "1.0.0",
        "identity_domain": "repository",
        "entity_kind": "repository",
        "authority": {"kind": "git-provider", "namespace": "github.com/acme"},
        "canonical_id": canonical_id,
        "status": "resolved",
        "native_identifiers": [],
        "locators": [],
        "aliases": [],
        "relationships": [],
        "evidence": [],
        "reason_codes": [],
    }
    value.update(extra)
    return value


class IdentityAlignTests(unittest.TestCase):
    def test_valid_records_are_deterministically_sorted(self):
        document = {"records": [record("zeta"), record("alpha")]}
        first = evaluate(document)
        second = evaluate(document)
        self.assertEqual(first, second)
        self.assertEqual([r["canonical_id"] for r in first["records"]], ["alpha", "zeta"])
        self.assertEqual(first["summary"]["by_status"], {"resolved": 2})

    def test_duplicate_canonical_claim_fails_closed(self):
        result = evaluate({"records": [record("same"), record("same")]})
        self.assertEqual([r["status"] for r in result["records"]], ["conflicting", "conflicting"])
        self.assertTrue(all("duplicate-canonical-claim" in r["reason_codes"] for r in result["records"]))

    def test_duplicate_immutable_native_id_fails_closed(self):
        native = [{"system": "github", "kind": "repository-id", "value": "123", "immutable": True}]
        result = evaluate({"records": [record("one", native_identifiers=native), record("two", native_identifiers=native)]})
        self.assertTrue(all("duplicate-immutable-native-id" in r["reason_codes"] for r in result["records"]))

    def test_unresolved_relationship_is_not_guessed(self):
        source = record("source", relationships=[{"type": "derived-from", "target": "absent"}])
        result = evaluate({"records": [source]})
        self.assertEqual(result["records"][0]["status"], "needs-review")
        self.assertIn("unresolved-relationship-target", result["records"][0]["reason_codes"])

    def test_digest_mismatch_shape_is_rejected(self):
        value = record("artifact", content_digest={"algorithm": "sha256", "value": "not-a-digest", "subject": "artifact-bytes"})
        result = evaluate({"records": [value]})
        self.assertIn("invalid-content-digest", result["records"][0]["reason_codes"])
        self.assertEqual(result["records"][0]["status"], "needs-review")

    def test_non_object_input_record_is_reported(self):
        result = evaluate({"records": ["not-an-object"]})
        self.assertEqual(result["records"][0]["status"], "conflicting")
        self.assertIn("record-not-object", result["records"][0]["reason_codes"])

    def test_input_without_records_is_rejected(self):
        with self.assertRaises(ValueError):
            evaluate({})


if __name__ == "__main__":
    unittest.main()
