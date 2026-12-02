#!/usr/bin/env python3
"""Offline FSA tests for the Auditable Open Public Transparency Engine."""
import importlib.util
import pathlib
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
PATH = ROOT / "fsa-api/core/engines/transparency/normalize.py"
SPEC = importlib.util.spec_from_file_location("fsa_transparency", PATH)
ENGINE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(ENGINE)


def sample(disclosure="public"):
    return {
        "event_id": "workflow:123",
        "occurred_at": "2026-12-02T16:00:00Z",
        "event_type": "workflow.completed",
        "actor": {"type": "automation", "ref": "internal-actor-42", "public_ref": "automation-bot", "email": "private@example.invalid"},
        "scope": {"type": "repository", "ref": "owner/project", "private_note": "do-not-disclose"},
        "outcome": "success",
        "disclosure": disclosure,
        "private_blob": "never publish this",
    }


class TransparencyTests(unittest.TestCase):
    def test_public_projection_is_allowlisted(self):
        result = ENGINE.normalize(sample())
        self.assertTrue(result["publicly_disclosable"])
        self.assertNotIn("private_blob", str(result["public_projection"]))
        self.assertNotIn("private@example.invalid", str(result["public_projection"]))
        self.assertNotIn("do-not-disclose", str(result["public_projection"]))
        self.assertIn("actor.email", result["withheld_input_fields"])
        self.assertIn("scope.private_note", result["withheld_input_fields"])
        self.assertNotIn("internal-actor-42", str(result["public_projection"]))
        self.assertEqual(result["public_projection"]["actor_public_ref"], "automation-bot")
        self.assertTrue(ENGINE.verify(result))

    def test_non_public_record_has_no_projection(self):
        result = ENGINE.normalize(sample("restricted"))
        self.assertIsNone(result["public_projection"])
        self.assertFalse(result["publicly_disclosable"])
        self.assertTrue(ENGINE.verify(result))

    def test_tampering_is_detected(self):
        result = ENGINE.normalize(sample())
        result["outcome"] = "failure"
        self.assertFalse(ENGINE.verify(result))

    def test_withheld_field_manifest_tampering_is_detected(self):
        result = ENGINE.normalize(sample())
        result["withheld_input_fields"] = []
        self.assertFalse(ENGINE.verify(result))

    def test_public_projection_tampering_is_detected(self):
        result = ENGINE.normalize(sample())
        result["public_projection"]["outcome"] = "forged"
        self.assertFalse(ENGINE.verify(result))

    def test_unknown_disclosure_fails_closed(self):
        with self.assertRaises(ValueError):
            ENGINE.normalize(sample("automatic"))


if __name__ == "__main__":
    unittest.main()
