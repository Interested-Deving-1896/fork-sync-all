"""Read-only Chargebee REST transport with injectable I/O for offline tests.

This module deliberately exposes GET operations only. It does not create or
modify customers, subscriptions, invoices, payments, hosted pages or webhooks.
"""

from __future__ import annotations

import base64
import json
import re
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from typing import Callable, Mapping


class ChargebeeError(Exception):
    """Base error for read-only provider calls."""


class ChargebeeTransportError(ChargebeeError):
    """Transport, timeout, or unexpected HTTP response."""


class ChargebeeRateLimited(ChargebeeError):
    """Provider returned HTTP 429; caller must apply bounded retry policy."""


class ChargebeeAPIError(ChargebeeError):
    """Provider returned a non-success API response."""


@dataclass(frozen=True)
class HTTPResponse:
    status: int
    headers: Mapping[str, str]
    body: bytes


Transport = Callable[[str, str, Mapping[str, str], float], HTTPResponse]


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


class UrllibGETTransport:
    """Small GET-only urllib transport; redirects are not followed."""

    def __init__(self) -> None:
        self._opener = urllib.request.build_opener(_NoRedirect())

    def __call__(self, method: str, url: str, headers: Mapping[str, str], timeout: float) -> HTTPResponse:
        if method != "GET":
            raise ValueError("Chargebee read-only transport permits GET only")
        request = urllib.request.Request(url, headers=dict(headers), method="GET")
        try:
            with self._opener.open(request, timeout=timeout) as response:
                return HTTPResponse(response.status, dict(response.headers.items()), response.read())
        except urllib.error.HTTPError as exc:
            return HTTPResponse(exc.code, dict(exc.headers.items()), exc.read())
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            raise ChargebeeTransportError("Chargebee request failed") from exc


class ChargebeeReadOnlyClient:
    """Bounded read-only API client. API key is never included in repr/errors."""

    def __init__(
        self,
        *,
        site_name: str,
        api_key: str,
        base_url: str,
        transport: Transport | None = None,
        timeout: float = 10.0,
        max_pages: int = 100,
        page_limit: int = 100,
    ) -> None:
        if not re.fullmatch(r"[A-Za-z0-9-]{1,50}", site_name):
            raise ValueError("invalid Chargebee site name")
        if not isinstance(api_key, str) or not api_key.strip() or ":" in api_key:
            raise ValueError("API key must be a non-empty Basic Auth username")
        parsed = urllib.parse.urlsplit(base_url)
        if (
            parsed.scheme != "https"
            or not parsed.hostname
            or not parsed.hostname.lower().endswith(".chargebee.com")
            or not parsed.hostname.lower().startswith(site_name.lower() + ".")
            or parsed.username is not None
            or parsed.password is not None
            or parsed.query
            or parsed.fragment
            or parsed.path.rstrip("/") != "/api/v2"
            or parsed.port not in (None, 443)
        ):
            raise ValueError("base URL must be an approved HTTPS Chargebee API v2 host")
        if not 0 < timeout <= 120:
            raise ValueError("timeout must be between 0 and 120 seconds")
        if not 1 <= max_pages <= 1000 or not 1 <= page_limit <= 100:
            raise ValueError("pagination bounds are invalid")
        self._api_key = api_key
        self._base_url = base_url.rstrip("/")
        self._transport = transport or UrllibGETTransport()
        self._timeout = timeout
        self._max_pages = max_pages
        self._page_limit = page_limit

    def __repr__(self) -> str:
        return (
            "ChargebeeReadOnlyClient("
            f"base_url={self._base_url!r}, timeout={self._timeout!r}, "
            "credentials=[REDACTED], methods=GET-only)"
        )

    def _get(self, resource: str, params: Mapping[str, str | int] | None = None) -> dict:
        if not re.fullmatch(r"[a-z][a-z0-9_]{0,63}(?:/[A-Za-z0-9_:-]{1,100})?", resource):
            raise ValueError("invalid Chargebee resource path")
        query = urllib.parse.urlencode(params or {})
        url = f"{self._base_url}/{resource}" + (f"?{query}" if query else "")
        token = base64.b64encode(f"{self._api_key}:".encode("utf-8")).decode("ascii")
        response = self._transport(
            "GET",
            url,
            {"Authorization": f"Basic {token}", "Accept": "application/json"},
            self._timeout,
        )
        if response.status == 429:
            raise ChargebeeRateLimited("Chargebee rate limit reached")
        if response.status < 200 or response.status >= 300:
            raise ChargebeeAPIError(f"Chargebee returned HTTP {response.status}")
        try:
            payload = json.loads(response.body.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ChargebeeTransportError("Chargebee returned invalid JSON") from exc
        if not isinstance(payload, dict):
            raise ChargebeeTransportError("Chargebee response envelope must be an object")
        return payload

    def retrieve(self, resource: str, resource_id: str) -> dict:
        if not isinstance(resource_id, str) or not re.fullmatch(r"[A-Za-z0-9_:-]{1,100}", resource_id):
            raise ValueError("invalid Chargebee resource identifier")
        payload = self._get(f"{resource}/{urllib.parse.quote(resource_id, safe='')}")
        singular = {
            "customers": "customer",
            "subscriptions": "subscription",
            "invoices": "invoice",
            "items": "item",
            "item_prices": "item_price",
            "events": "event",
            "credit_notes": "credit_note",
            "transactions": "transaction",
            "hosted_pages": "hosted_page",
        }.get(resource, resource.rstrip("s"))
        if singular not in payload or not isinstance(payload[singular], dict):
            raise ChargebeeTransportError("Chargebee retrieve response has no resource envelope")
        return payload[singular]

    def list_all(self, resource: str, *, filters: Mapping[str, str | int] | None = None) -> list[dict]:
        """Read every page or fail; repeated cursors and page exhaustion are errors."""
        results: list[dict] = []
        offset: str | None = None
        seen_offsets: set[str] = set()
        for _ in range(self._max_pages):
            params: dict[str, str | int] = dict(filters or {})
            params["limit"] = self._page_limit
            if offset is not None:
                params["offset"] = offset
            payload = self._get(resource, params)
            page = payload.get("list")
            if not isinstance(page, list) or any(not isinstance(item, dict) for item in page):
                raise ChargebeeTransportError("Chargebee list response has invalid list envelope")
            results.extend(page)
            next_offset = payload.get("next_offset")
            if next_offset in (None, ""):
                return results
            if not isinstance(next_offset, str) or next_offset in seen_offsets:
                raise ChargebeeTransportError("Chargebee pagination cursor is invalid or repeated")
            seen_offsets.add(next_offset)
            offset = next_offset
        raise ChargebeeTransportError("Chargebee pagination exceeded configured page bound")
