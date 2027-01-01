"""Offline tests for the FSA-to-AIE webhook intent boundary."""
from __future__ import annotations

import importlib.util
from pathlib import Path
import unittest

MODULE_PATH = (
    Path(__file__).resolve().parents[1]
    / "fsa-api" / "core" / "adapters" / "incus" / "aie_job_intent.py"
)
SPEC = importlib.util.spec_from_file_location("aie_job_intent", MODULE_PATH)
assert SPEC is not None and SPEC.loader is not None
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)
IntentError = MODULE.IntentError
normalize_workflow_job_event = MODULE.normalize_workflow_job_event


def event():
    return {
        "action": "queued",
        "workflow_job": {
            "id": 1234,
            "run_id": 5678,
            "run_attempt": 2,
            "name": "build-linux",
            "head_sha": "a" * 40,
            "labels": ["self-hosted", "linux", "x86_64"],
        },
        "repository": {"id": 99, "full_name": "owner/repository"},
    }


class AIEJobIntentTests(unittest.TestCase):
    def normalize(self, payload=None, **kwargs):
        return normalize_workflow_job_event(
            event() if payload is None else payload,
            event_name=kwargs.get("event_name", "workflow_job"),
            signature_verified=kwargs.get("signature_verified", True),
        )

    def test_normalizes_immutable_job_identity_without_side_effects(self):
        result = self.normalize()
        self.assertEqual(result["decision"], "accepted_for_target_planning")
        self.assertFalse(result["side_effects"])
        self.assertEqual(result["source"]["commit"], "a" * 40)
        self.assertEqual(result["job"]["job_key"], "github-99-1234-2")
        self.assertEqual(result["provisioning"], "not_requested")
        self.assertIsNone(result["target_descriptor"])

    def test_labels_remain_untrusted_hints(self):
        result = self.normalize()
        self.assertIn("labels_untrusted", result["job"])
        self.assertNotIn("profile", result["job"])
        self.assertNotIn("instance_type", result)

    def test_requires_caller_verified_signature(self):
        with self.assertRaisesRegex(IntentError, "signature"):
            self.normalize(signature_verified=False)

    def test_rejects_other_event_names(self):
        with self.assertRaisesRegex(IntentError, "workflow_job"):
            self.normalize(event_name="push")

    def test_ignores_non_queued_actions(self):
        payload = event()
        payload["action"] = "completed"
        result = self.normalize(payload)
        self.assertEqual(result["decision"], "ignored")
        self.assertFalse(result["side_effects"])

    def test_rejects_boolean_or_invalid_ids(self):
        payload = event()
        payload["workflow_job"]["id"] = True
        with self.assertRaisesRegex(IntentError, "positive integer"):
            self.normalize(payload)

    def test_rejects_short_or_mutable_source_refs(self):
        payload = event()
        payload["workflow_job"]["head_sha"] = "main"
        with self.assertRaisesRegex(IntentError, "immutable Git object ID"):
            self.normalize(payload)

    def test_rejects_duplicate_or_malformed_labels(self):
        payload = event()
        payload["workflow_job"]["labels"] = ["linux", "linux"]
        with self.assertRaisesRegex(IntentError, "unique"):
            self.normalize(payload)

    def test_rejects_missing_repository_identity(self):
        payload = event()
        payload["repository"]["id"] = 0
        with self.assertRaisesRegex(IntentError, "repository.id"):
            self.normalize(payload)


if __name__ == "__main__":
    unittest.main()
