"""Strictly read-only Bugzilla REST client for the FSA maintenance engine.

No mutation methods are intentionally exposed. Credentials are read from an
environment variable and sent only in the X-BUGZILLA-API-KEY header.
"""
from __future__ import annotations

import json
import os
import urllib.error
import urllib.parse
import urllib.request
from typing import Any


class BugzillaError(RuntimeError):
    """Sanitized transport or API error; never includes credentials or URLs."""


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


class BugzillaReadOnlyClient:
    def __init__(
        self,
        base_url: str,
        allowed_hosts: set[str] | frozenset[str],
        api_key_env: str = "BUGZILLA_API_KEY",
        timeout: float = 10.0,
        opener=None,
    ):
        parsed = urllib.parse.urlsplit(base_url)
        host = (parsed.hostname or "").lower()
        if parsed.scheme != "https" or not host or parsed.username or parsed.password:
            raise ValueError("Bugzilla base URL must be HTTPS without embedded credentials")
        if parsed.port not in (None, 443):
            raise ValueError("non-standard Bugzilla ports are not permitted")
        normalized = {item.lower().rstrip(".") for item in allowed_hosts}
        if host not in normalized:
            raise ValueError("Bugzilla host is not explicitly allowlisted")
        if parsed.query or parsed.fragment:
            raise ValueError("Bugzilla base URL must not contain query or fragment")
        if timeout <= 0 or timeout > 60:
            raise ValueError("timeout must be greater than 0 and at most 60 seconds")

        self.base_url = base_url.rstrip("/")
        self.api_key_env = api_key_env
        self.timeout = timeout
        self._opener = opener or urllib.request.build_opener(_NoRedirect())

    def _get(self, path: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        if not path.startswith("/") or ".." in path.split("/"):
            raise ValueError("invalid Bugzilla API path")
        query = urllib.parse.urlencode(
            [(key, value) for key, value in (params or {}).items() if value is not None],
            doseq=True,
        )
        url = self.base_url + "/rest" + path
        if query:
            url += "?" + query
        headers = {"Accept": "application/json", "User-Agent": "FSA-Bugzilla-ReadOnly/1"}
        api_key = os.environ.get(self.api_key_env)
        if api_key:
            headers["X-BUGZILLA-API-KEY"] = api_key
        request = urllib.request.Request(url, headers=headers, method="GET")
        try:
            response = self._opener.open(request, timeout=self.timeout)
            try:
                payload = response.read()
            finally:
                close = getattr(response, "close", None)
                if close:
                    close()
        except urllib.error.HTTPError as exc:
            # Do not expose provider response bodies, URLs, or redirect targets.
            raise BugzillaError(f"Bugzilla returned HTTP {exc.code}") from None
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            raise BugzillaError("Bugzilla request failed") from None
        try:
            data = json.loads(payload.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError, AttributeError):
            raise BugzillaError("Bugzilla returned invalid JSON") from None
        if not isinstance(data, dict):
            raise BugzillaError("Bugzilla returned an unexpected response shape")
        if data.get("error"):
            code = data.get("code")
            safe_code = str(code)[:32] if isinstance(code, (str, int)) else "unknown"
            raise BugzillaError(f"Bugzilla API error ({safe_code})")
        return data

    def search_bugs(self, params: dict[str, Any] | None = None) -> dict[str, Any]:
        """Search reports; caller controls filters and bounded pagination."""
        return self._get("/bug", params)

    def get_bug(self, bug_id: int, include_fields: list[str] | None = None) -> dict[str, Any]:
        self._validate_bug_id(bug_id)
        fields = include_fields or ["id", "summary", "status", "product", "component",
                                    "version", "severity", "priority", "last_change_time"]
        return self._get(f"/bug/{bug_id}", {"include_fields": fields})

    def get_history(self, bug_id: int) -> dict[str, Any]:
        self._validate_bug_id(bug_id)
        return self._get(f"/bug/{bug_id}/history")

    def get_comments(self, bug_id: int) -> dict[str, Any]:
        self._validate_bug_id(bug_id)
        return self._get(f"/bug/{bug_id}/comment")

    @staticmethod
    def _validate_bug_id(bug_id: int) -> None:
        if isinstance(bug_id, bool) or not isinstance(bug_id, int) or bug_id <= 0:
            raise ValueError("Bugzilla bug ID must be a positive integer")
