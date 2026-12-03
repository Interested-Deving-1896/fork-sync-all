#!/usr/bin/env python3
"""Bounded, read-only Appwrite REST adapter for the project inspection endpoint.

Credentials are injected by an already-authorized caller; this module never
resolves credential references, reads environment variables, or persists keys.
"""
from __future__ import annotations

import json
import re
import ssl
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

_MAX_RESPONSE_BYTES = 1_048_576
_DEFAULT_TIMEOUT = 10
_SECRET_KEY = re.compile(r"(key|token|secret|password|authorization|credential)", re.I)


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


class AppwriteReadOnlyError(RuntimeError):
    """Sanitized provider or transport failure."""


def _validate_endpoint(endpoint: str) -> str:
    parsed = urlsplit(endpoint)
    if parsed.scheme not in {"https", "http"} or not parsed.hostname:
        raise ValueError("endpoint must be an absolute HTTP(S) URL")
    if parsed.username is not None or parsed.password is not None:
        raise ValueError("endpoint userinfo is forbidden")
    if parsed.query or parsed.fragment:
        raise ValueError("endpoint query and fragment are forbidden")
    if parsed.scheme == "http":
        host = parsed.hostname.lower()
        if host not in {"localhost", "127.0.0.1", "::1"} and not host.endswith(".localhost"):
            raise ValueError("HTTP is permitted only for loopback development endpoints")
    return endpoint.rstrip("/")


def _redact(value: Any) -> Any:
    if isinstance(value, dict):
        return {
            key: "[REDACTED]" if _SECRET_KEY.search(str(key)) else _redact(child)
            for key, child in value.items()
        }
    if isinstance(value, list):
        return [_redact(child) for child in value]
    return value


def inspect_project(
    *,
    endpoint: str,
    project_id: str,
    api_key: str,
    timeout: int = _DEFAULT_TIMEOUT,
    opener: Any = None,
) -> dict[str, Any]:
    """GET /v1/project only; never performs a write or follows redirects.

    The API key must be supplied by the caller from FSA's approved secret
    handling path. It is sent only in X-Appwrite-Key and is never returned.
    """
    base = _validate_endpoint(endpoint)
    if not isinstance(project_id, str) or not project_id.strip() or len(project_id) > 128:
        raise ValueError("project_id must be a non-empty identifier of at most 128 characters")
    if not isinstance(api_key, str) or not api_key or len(api_key) > 4096:
        raise ValueError("api_key must be supplied by the approved caller")
    if not isinstance(timeout, int) or isinstance(timeout, bool) or not 1 <= timeout <= 30:
        raise ValueError("timeout must be an integer between 1 and 30 seconds")

    request = Request(
        base + "/project",
        headers={
            "Accept": "application/json",
            "X-Appwrite-Project": project_id,
            "X-Appwrite-Key": api_key,
        },
        method="GET",
    )
    client = opener or build_opener(_NoRedirect(),)
    try:
        response = client.open(request, timeout=timeout)
        with response:
            raw = response.read(_MAX_RESPONSE_BYTES + 1)
            status = getattr(response, "status", 200)
            headers = getattr(response, "headers", {})
    except HTTPError as exc:
        # Do not include provider body/headers: they may contain sensitive data.
        raise AppwriteReadOnlyError(f"Appwrite returned HTTP {exc.code}") from None
    except (URLError, TimeoutError, ssl.SSLError, OSError):
        raise AppwriteReadOnlyError("Appwrite request failed or timed out") from None

    if status < 200 or status >= 300:
        raise AppwriteReadOnlyError(f"Appwrite returned HTTP {status}")
    if len(raw) > _MAX_RESPONSE_BYTES:
        raise AppwriteReadOnlyError("Appwrite response exceeded the 1 MiB safety limit")
    try:
        payload = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        raise AppwriteReadOnlyError("Appwrite returned a non-JSON response") from None
    if not isinstance(payload, dict):
        raise AppwriteReadOnlyError("Appwrite returned an unexpected response shape")

    version = None
    if headers:
        version = headers.get("X-Appwrite-Response-Format") or headers.get("x-appwrite-response-format")
    return {
        "provider": "appwrite",
        "operation": "project.read",
        "http_method": "GET",
        "http_status": status,
        "provider_api_version": version,
        "project": _redact(payload),
        "read_only": True,
        "mutation_performed": False,
        "credential_value_returned": False,
        "response_truncated": False,
    }
