"""Offline tests for GitHub webhook HMAC verification."""
from __future__ import annotations

import hashlib
import hmac
import importlib.util
from pathlib import Path
import unittest

MODULE_PATH = (
    Path(__file__).resolve().parents[1]
    / "fsa-api" / "core" / "adapters" / "incus"
    / "github_webhook_signature.py"
)
SPEC = importlib.util.spec_from_file_location("github_webhook_signature", MODULE_PATH)
assert SPEC is not None and SPEC.loader is not None
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)
verify = MODULE.verify_github_webhook_signature


class GithubWebhookSignatureTests(unittest.TestCase):
    def setUp(self):
        self.secret = b"test-only-secret"
        self.body = b'{"action":"queued","workflow_job":{"id":1}}'
        digest = hmac.new(self.secret, self.body, hashlib.sha256).hexdigest()
        self.signature = "sha256=" + digest

    def test_accepts_valid_signature_for_exact_raw_body(self):
        self.assertTrue(verify(self.body, self.signature, self.secret))

    def test_rejects_body_tampering(self):
        self.assertFalse(verify(self.body + b" ", self.signature, self.secret))

    def test_rejects_wrong_secret(self):
        self.assertFalse(verify(self.body, self.signature, b"other-secret"))

    def test_rejects_missing_or_malformed_signature(self):
        for header in (None, "", "sha1=" + "0" * 40, "sha256=bad", "SHA256=" + "0" * 64):
            self.assertFalse(verify(self.body, header, self.secret))

    def test_missing_secret_is_a_configuration_error(self):
        with self.assertRaisesRegex(ValueError, "non-empty bytes"):
            verify(self.body, self.signature, b"")

    def test_body_must_be_raw_bytes(self):
        with self.assertRaisesRegex(TypeError, "raw_body must be bytes"):
            verify(self.body.decode("utf-8"), self.signature, self.secret)


if __name__ == "__main__":
    unittest.main()
