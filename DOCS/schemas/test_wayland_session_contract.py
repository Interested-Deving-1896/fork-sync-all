#!/usr/bin/env python3
"""Dependency-free smoke checks for the FSA Wayland session contract.

These checks protect the checked-in schema/fixture relationship and key deny-by-
default invariants. They are not a complete JSON Schema Draft 2020-12 validator.
"""
from __future__ import annotations

import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCHEMA_PATH = ROOT / "DOCS/schemas/wayland-session-v1.schema.json"
FIXTURE_PATH = ROOT / "DOCS/schemas/fixtures/session-request-minimal.json"


def load_inputs():
    return json.loads(SCHEMA_PATH.read_text()), json.loads(FIXTURE_PATH.read_text())


class WaylandContractSmokeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.schema, cls.fixture = load_inputs()

    def test_schema_declares_draft_2020_12_and_three_envelopes(self):
        self.assertEqual(
            self.schema["$schema"],
            "https://json-schema.org/draft/2020-12/schema",
        )
        self.assertEqual(
            set(self.schema["$defs"]),
            {"id", "timestamp", "sessionRequest", "capabilitySet", "session", "sessionEvent"},
        )
        self.assertEqual(len(self.schema["oneOf"]), 3)

    def test_minimal_fixture_is_a_safe_session_request(self):
        self.assertEqual(self.fixture["kind"], "SessionRequest")
        self.assertEqual(self.fixture["apiVersion"], "v1")
        self.assertTrue(self.fixture["applicationAllowlist"])
        capabilities = self.fixture["requestedCapabilities"]
        for capability in (
            "clipboardRead", "clipboardWrite", "fileTransferIn",
            "fileTransferOut", "audio", "screenCapture", "multiOutput",
        ):
            self.assertIs(capabilities[capability], False)

    def test_request_schema_rejects_unknown_properties(self):
        request = self.schema["$defs"]["sessionRequest"]
        self.assertIs(request["additionalProperties"], False)
        capabilities = self.schema["$defs"]["capabilitySet"]
        self.assertIs(capabilities["additionalProperties"], False)

    def test_display_limits_are_bounded(self):
        display = self.schema["$defs"]["sessionRequest"]["properties"]["display"]
        props = display["properties"]
        self.assertEqual((props["width"]["minimum"], props["width"]["maximum"]), (320, 7680))
        self.assertEqual((props["height"]["minimum"], props["height"]["maximum"]), (240, 4320))
        self.assertEqual((props["scale"]["minimum"], props["scale"]["maximum"]), (0.5, 4))

    def test_capability_defaults_are_deny(self):
        for definition in self.schema["$defs"]["capabilitySet"]["properties"].values():
            self.assertEqual(definition, {"type": "boolean", "default": False})

    def test_session_and_event_envelopes_do_not_accept_endpoint_or_token_fields(self):
        for name in ("session", "sessionEvent", "sessionRequest"):
            properties = self.schema["$defs"][name]["properties"]
            self.assertNotIn("endpoint", properties)
            self.assertNotIn("streamUrl", properties)
            self.assertNotIn("token", properties)
            self.assertNotIn("socketPath", properties)


if __name__ == "__main__":
    unittest.main(verbosity=2)
