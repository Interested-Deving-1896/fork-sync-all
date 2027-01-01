"""Verify GitHub webhook signatures against the exact raw request body.

The caller must read the request body once as bytes, obtain the configured
secret from its secret manager, and reject the request unless verification
returns True. This module never reads environment variables or logs secrets.
"""
from __future__ import annotations

import hashlib
import hmac
import re

_SIGNATURE = re.compile(r"^sha256=[0-9a-f]{64}$")


def verify_github_webhook_signature(
    raw_body: bytes, signature_header: str | None, secret: bytes
) -> bool:
    """Return whether X-Hub-Signature-256 matches the exact raw body.

    A missing/empty secret is a configuration error and raises ValueError.
    Malformed or missing signatures fail closed with False. The body must be
    the original request bytes, not parsed or re-serialized JSON.
    """
    if not isinstance(secret, bytes) or not secret:
        raise ValueError("webhook secret must be non-empty bytes")
    if not isinstance(raw_body, bytes):
        raise TypeError("raw_body must be bytes")
    if not isinstance(signature_header, str) or not _SIGNATURE.fullmatch(signature_header):
        return False

    expected = "sha256=" + hmac.new(secret, raw_body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, signature_header)
