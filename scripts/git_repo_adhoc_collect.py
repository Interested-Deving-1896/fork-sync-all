"""Explicit-scope, read-only GitHub/GitLab inventory collector for FSA.

No writes, credential discovery, scope inference, mirror inference, or network
activity occurs at import time. Tokens are supplied by the invoking FSA
process through an explicitly named environment variable.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from datetime import datetime, timezone
from typing import Callable
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlencode, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener


Transport = Callable[[str, dict[str, str]], tuple[bytes, dict[str, str]]]
_NEXT_LINK = re.compile(r'<([^>]+)>\s*;\s*rel="next"')


class CollectionFailure(Exception):
    """A provider response cannot safely be represented as complete inventory."""


class _RejectRedirects(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def _safe_api_base(provider: str, api_base: str | None) -> str:
    default = "https://api.github.com" if provider == "github" else "https://gitlab.com/api/v4"
    base = (api_base or default).rstrip("/")
    parsed = urlsplit(base)
    if parsed.scheme != "https" or not parsed.netloc or parsed.username or parsed.password:
        raise ValueError("API base must be an HTTPS URL without embedded credentials")
    if parsed.query or parsed.fragment:
        raise ValueError("API base must not contain query or fragment components")
    return base


def _http_get(url: str, headers: dict[str, str]) -> tuple[bytes, dict[str, str]]:
    request = Request(url, headers=headers, method="GET")
    try:
        with build_opener(_RejectRedirects).open(request, timeout=30) as response:
            return response.read(), dict(response.headers.items())
    except HTTPError as exc:
        # Never include response bodies or request headers in error messages.
        raise CollectionFailure(f"provider_http_status_{exc.code}") from None
    except (URLError, TimeoutError, OSError):
        raise CollectionFailure("provider_transport_error") from None


def _same_origin_next(current_url: str, candidate: str) -> str:
    try:
        current_parts, next_parts = urlsplit(current_url), urlsplit(candidate)
    except ValueError:
        raise CollectionFailure("pagination_link_invalid") from None
    if next_parts.username or next_parts.password or next_parts.fragment:
        raise CollectionFailure("pagination_link_invalid")
    if (next_parts.scheme, next_parts.netloc) != (current_parts.scheme, current_parts.netloc):
        raise CollectionFailure("pagination_link_origin_mismatch")
    if next_parts.path != current_parts.path:
        raise CollectionFailure("pagination_link_path_mismatch")
    return candidate


def _page_url(provider: str, base: str, scope_kind: str, scope: str, page: int) -> str:
    encoded_scope = quote(scope, safe="")
    if provider == "github":
        prefix = "orgs" if scope_kind == "organization" else "users"
        endpoint = f"{base}/{prefix}/{encoded_scope}/repos"
        params = {"type": "all" if scope_kind == "organization" else "owner", "per_page": "100", "page": str(page)}
    else:
        if scope_kind == "group":
            endpoint = f"{base}/groups/{encoded_scope}/projects"
            params = {"include_subgroups": "true", "with_shared": "false", "per_page": "100", "page": str(page)}
        else:
            endpoint = f"{base}/users/{encoded_scope}/projects"
            params = {"per_page": "100", "page": str(page)}
    return endpoint + "?" + urlencode(params)


def _pages(
    provider: str,
    base: str,
    scope_kind: str,
    scope: str,
    headers: dict[str, str],
    transport: Transport,
    max_pages: int,
) -> tuple[list[dict], list[str], bool]:
    records: list[dict] = []
    evidence: list[str] = []
    url = _page_url(provider, base, scope_kind, scope, 1)
    seen: set[str] = set()
    page_count = 0
    while url:
        if url in seen:
            evidence.append("pagination_cursor_repeated")
            return records, evidence, False
        if page_count >= max_pages:
            evidence.append("pagination_page_limit_reached")
            return records, evidence, False
        seen.add(url)
        try:
            body, response_headers = transport(url, headers)
        except CollectionFailure as exc:
            evidence.append(str(exc))
            return records, evidence, False
        try:
            payload = json.loads(body.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            evidence.append("provider_response_invalid_json")
            return records, evidence, False
        if not isinstance(payload, list) or any(not isinstance(item, dict) for item in payload):
            evidence.append("provider_response_invalid_shape")
            return records, evidence, False
        records.extend(payload)
        page_count += 1
        evidence.append(f"page:{page_count}:items:{len(payload)}")
        normalized_headers = {key.lower(): value for key, value in response_headers.items()}
        if provider == "github":
            link = normalized_headers.get("link", "")
            next_match = _NEXT_LINK.search(link)
            if next_match:
                try:
                    url = _same_origin_next(url, next_match.group(1))
                except CollectionFailure as exc:
                    evidence.append(str(exc))
                    return records, evidence, False
            else:
                url = ""
        else:
            next_page = normalized_headers.get("x-next-page", "").strip()
            if next_page:
                if not next_page.isdigit() or int(next_page) <= 0:
                    evidence.append("pagination_header_invalid")
                    return records, evidence, False
                url = _page_url(provider, base, scope_kind, scope, int(next_page))
            else:
                url = ""
    evidence.append(f"pages_read:{page_count}")
    return records, evidence, True


def collect_inventory(
    *,
    provider: str,
    scope_kind: str,
    scope: str,
    token: str,
    api_base: str | None = None,
    transport: Transport = _http_get,
    max_pages: int = 1000,
    observed_at: str | None = None,
    allow_provider_reads: bool = False,
) -> dict:
    """Collect one explicitly configured provider scope; never infer cross-forge edges."""
    if not allow_provider_reads:
        raise ValueError("provider reads are disabled; explicit allow_provider_reads opt-in is required")
    valid_kinds = {"github": {"organization", "user"}, "gitlab": {"group", "user"}}
    if provider not in valid_kinds or scope_kind not in valid_kinds[provider]:
        raise ValueError("unsupported provider/scope-kind combination")
    if not isinstance(scope, str) or not scope.strip():
        raise ValueError("an explicit non-empty provider scope is required")
    if not isinstance(token, str) or not token:
        raise ValueError("an explicit provider token is required")
    if max_pages < 1:
        raise ValueError("max_pages must be positive")

    base = _safe_api_base(provider, api_base)
    auth_header = "Authorization" if provider == "github" else "PRIVATE-TOKEN"
    auth_value = f"Bearer {token}" if provider == "github" else token
    headers = {
        auth_header: auth_value,
        "Accept": "application/vnd.github+json" if provider == "github" else "application/json",
        "User-Agent": "FSA-AdHoc-Inventory/1.0",
    }
    timestamp = observed_at or datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
    raw, evidence, complete = _pages(provider, base, scope_kind, scope.strip(), headers, transport, max_pages)
    repositories: list[dict] = []
    nodes: list[dict] = []
    seen_ids: set[str] = set()
    for item in raw:
        native_id = item.get("id")
        name = item.get("name") or item.get("path")
        canonical_url = item.get("html_url") if provider == "github" else item.get("web_url")
        branch = item.get("default_branch")
        namespace = item.get("owner", {}).get("login") if provider == "github" and isinstance(item.get("owner"), dict) else item.get("namespace", {}).get("full_path") if isinstance(item.get("namespace"), dict) else None
        parsed_canonical = None
        if isinstance(canonical_url, str):
            try:
                parsed_canonical = urlsplit(canonical_url)
            except ValueError:
                pass
        if (native_id is None or not name or not canonical_url or not branch or not namespace
                or parsed_canonical is None or parsed_canonical.scheme != "https" or not parsed_canonical.netloc
                or parsed_canonical.username or parsed_canonical.password):
            evidence.append("repository_record_missing_required_identity_or_default_branch")
            complete = False
            continue
        native_id = str(native_id)
        if native_id in seen_ids:
            evidence.append("duplicate_provider_native_repository_id")
            complete = False
            continue
        seen_ids.add(native_id)
        logical_id = f"{provider}:{native_id}"
        node_id = f"{provider}:repository:{native_id}"
        archived = bool(item.get("archived", False))
        observation = {
            "observed_at": timestamp,
            "revision": item.get("pushed_at") or item.get("last_activity_at"),
            "freshness": "fresh",
            "completeness": "complete" if complete else "incomplete",
            "evidence": [f"{provider}:{scope_kind}:{scope.strip()}", "authenticated_read_only_api"],
        }
        repositories.append({
            "schema_version": "1.0.0",
            "logical_repository_id": logical_id,
            "canonical_identity": canonical_url,
            "name": name,
            "owner": namespace,
            "visibility": item.get("visibility") if item.get("visibility") in {"public", "private", "internal"} else "unknown",
            "archived": archived,
            "provider": provider,
            "provider_repository_id": native_id,
            "default_branch": branch,
            "ownership": {"owner_system": "fsa", "owner_id": "fsa"},
            "lifecycle_state": "archived" if archived else "active",
            "capabilities": ["read_only_inventory"],
            "observation": observation,
        })
        nodes.append({
            "schema_version": "1.0.0",
            "node_id": node_id,
            "logical_repository_id": logical_id,
            "node_kind": "forge_repository",
            "provider": provider,
            "provider_node_id": native_id,
            "host": urlsplit(canonical_url).netloc,
            "namespace": namespace,
            "url": canonical_url,
            "management_state": "read_only",
            "capabilities": ["read_only_inventory"],
            "observation": dict(observation),
        })

    # A malformed later record makes every profile from this observation partial.
    if not complete:
        for profile in repositories:
            profile["observation"]["completeness"] = "incomplete"
        for node in nodes:
            node["observation"]["completeness"] = "incomplete"
    state = "complete" if complete else "incomplete"
    evidence.insert(0, f"scope:{provider}:{scope_kind}:{scope.strip()}")
    return {
        "schema_version": "1.0.0",
        "hub_id": "fsa-repository-hub",
        "observed_at": timestamp,
        "inventory_state": state,
        "repositories": repositories,
        "nodes": nodes,
        "edges": [],
        "evidence": list(dict.fromkeys(evidence)),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--provider", choices=("github", "gitlab"), required=True)
    parser.add_argument("--scope-kind", required=True, choices=("organization", "group", "user"))
    parser.add_argument("--scope", required=True, help="Explicit organization/group/user slug or ID")
    parser.add_argument("--token-env", help="Environment variable containing the provider token")
    parser.add_argument("--api-base", help="Optional HTTPS API base for an explicitly configured forge")
    parser.add_argument("--max-pages", type=int, default=1000)
    parser.add_argument("--enable-provider-reads", action="store_true", help="Explicitly opt in to authenticated read-only provider API calls")
    args = parser.parse_args()
    expected_kind = {"github": {"organization", "user"}, "gitlab": {"group", "user"}}
    if args.scope_kind not in expected_kind[args.provider]:
        parser.error("scope-kind does not match provider")
    token_env = args.token_env or ("GH_TOKEN" if args.provider == "github" else "GITLAB_TOKEN")
    token = os.environ.get(token_env, "")
    try:
        result = collect_inventory(
            provider=args.provider,
            scope_kind=args.scope_kind,
            scope=args.scope,
            token=token,
            api_base=args.api_base,
            max_pages=args.max_pages,
            allow_provider_reads=args.enable_provider_reads,
        )
    except ValueError as exc:
        parser.error(str(exc))
    json.dump(result, sys.stdout, sort_keys=True)
    sys.stdout.write("\n")
    return 0 if result["inventory_state"] == "complete" else 2


if __name__ == "__main__":
    raise SystemExit(main())
