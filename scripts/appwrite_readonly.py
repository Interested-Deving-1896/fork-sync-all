#!/usr/bin/env python3
"""Bounded, read-only Appwrite REST adapter for the project inspection endpoint.

Credentials are injected by an already-authorized caller; this module never
resolves credential references, reads environment variables, or persists keys.
"""
from __future__ import annotations

import json
import re
import ssl
from typing import Any, Sequence
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

_MAX_RESPONSE_BYTES = 1_048_576
_DEFAULT_TIMEOUT = 10
_SECRET_KEY = re.compile(r"(key|token|secret|password|authorization|credential)", re.I)
_SAFE_ID = re.compile(r"^[A-Za-z0-9._-]{1,128}$")
_CONTROL = re.compile(r"[\\x00-\\x1f\\x7f]")


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


class AppwriteReadOnlyError(RuntimeError):
    """Sanitized provider or transport failure."""


def _validate_endpoint(endpoint: str, allowed_hosts: Sequence[str]) -> str:
    parsed = urlsplit(endpoint)
    if parsed.scheme not in {"https", "http"} or not parsed.hostname:
        raise ValueError("endpoint must be an absolute HTTP(S) URL")
    if parsed.username is not None or parsed.password is not None:
        raise ValueError("endpoint userinfo is forbidden")
    if parsed.query or parsed.fragment:
        raise ValueError("endpoint query and fragment are forbidden")
    try:
        parsed.port
    except ValueError:
        raise ValueError("endpoint port is invalid") from None
    host = parsed.hostname.lower().rstrip(".")
    cloud_host = host == "cloud.appwrite.io" or host.endswith(".cloud.appwrite.io")
    loopback = host in {"localhost", "127.0.0.1", "::1"} or host.endswith(".localhost")
    explicit = host in {item.lower().rstrip(".") for item in allowed_hosts}
    if not (cloud_host or loopback or explicit):
        raise ValueError("endpoint host must be Appwrite Cloud, loopback, or explicitly allowlisted")
    if parsed.scheme == "http" and not loopback:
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
    allowed_hosts: Sequence[str] = (),
    opener: Any = None,
) -> dict[str, Any]:
    """GET /v1/project only; never performs a write or follows redirects.

    The API key must be supplied by the caller from FSA's approved secret
    handling path. It is sent only in X-Appwrite-Key and is never returned.
    """
    base = _validate_endpoint(endpoint, allowed_hosts)
    if not isinstance(project_id, str) or not _SAFE_ID.fullmatch(project_id):
        raise ValueError("project_id must contain only letters, digits, dot, underscore or hyphen")
    if not isinstance(api_key, str) or not api_key or len(api_key) > 4096 or _CONTROL.search(api_key):
        raise ValueError("api_key must be a valid header-safe value supplied by the approved caller")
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

    return {
        "provider": "appwrite",
        "operation": "project.read",
        "http_method": "GET",
        "http_status": status,
        "project": _redact(payload),
        "read_only": True,
        "mutation_performed": False,
        "credential_value_returned": False,
        "response_truncated": False,
    }
