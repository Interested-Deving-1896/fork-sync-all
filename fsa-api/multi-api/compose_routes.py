#!/usr/bin/env python3
"""Validate and compose route manifests from an FSA Multi-API registry.

This is a read-only manifest operation: it never imports or executes adapters.
"""
from __future__ import annotations

import argparse
import os
import re
import sys
from pathlib import Path

import yaml

API_ID = re.compile(r"^[a-z][a-z0-9-]{1,62}$")
METHODS = {"GET", "POST", "PUT", "PATCH", "DELETE", "ANY"}
SAFE_ROUTE = re.compile(r"^/[A-Za-z0-9_./:{}-]*$")
CONTRACT_VERSION = re.compile(r"^[0-9]+(?:\.[0-9]+){0,2}$")


class RegistryError(ValueError):
    pass


def load_yaml(path: Path):
    try:
        with path.open(encoding="utf-8") as stream:
            return yaml.safe_load(stream) or {}
    except (OSError, yaml.YAMLError) as exc:
        raise RegistryError(f"cannot read YAML {path}: {exc}") from exc


def safe_repo_path(value: str, repo_root: Path, field: str) -> Path:
    if value is None:
        value = ""
    if not isinstance(value, str) or os.path.isabs(value):
        raise RegistryError(f"{field} must be a repository-relative path")
    candidate = (repo_root / value).resolve()
    root = repo_root.resolve()
    if candidate != root and root not in candidate.parents:
        raise RegistryError(f"{field} escapes repository root: {value}")
    return candidate


def safe_route(value: str, field: str, *, allow_root: bool = False) -> str:
    """Validate a URL route without dot-segment or ambiguous slash traversal."""
    if not isinstance(value, str) or not SAFE_ROUTE.fullmatch(value) or not value.startswith("/"):
        raise RegistryError(f"{field} must be an absolute, safe URL path")
    if "//" in value or (value.endswith("/") and not (allow_root and value == "/")):
        raise RegistryError(f"{field} must not contain empty path segments")
    segments = value.split("/")[1:]
    if any(segment in {".", ".."} for segment in segments):
        raise RegistryError(f"{field} must not contain dot segments")
    return value


def compose(registry_path: Path, repo_root: Path):
    registry = load_yaml(registry_path)
    if registry.get("schema_version") != "1.0":
        raise RegistryError("schema_version must be '1.0'")
    if registry.get("collision_policy") != "reject":
        raise RegistryError("collision_policy must be 'reject'")
    apis = registry.get("apis")
    if not isinstance(apis, list) or not apis:
        raise RegistryError("apis must be a non-empty list")

    ids, orders, route_owners, merged = set(), set(), {}, []
    normalized = sorted(apis, key=lambda item: item.get("order", -1) if isinstance(item, dict) else -1)
    for api in normalized:
        if not isinstance(api, dict):
            raise RegistryError("each API entry must be a mapping")
        api_id = api.get("id")
        if not isinstance(api_id, str) or not API_ID.fullmatch(api_id):
            raise RegistryError(f"invalid API id: {api_id!r}")
        if api_id in ids:
            raise RegistryError(f"duplicate API id: {api_id}")
        ids.add(api_id)

        order = api.get("order")
        if not isinstance(order, int) or isinstance(order, bool) or order < 0 or order in orders:
            raise RegistryError(f"API {api_id}: order must be a unique non-negative integer")
        orders.add(order)
        if not isinstance(api.get("owner"), str) or not api["owner"].strip():
            raise RegistryError(f"API {api_id}: owner is required")
        if api.get("role") not in {"foundation", "domain", "extension"}:
            raise RegistryError(f"API {api_id}: unsupported role")
        version = api.get("contract_version")
        if not isinstance(version, str) or not CONTRACT_VERSION.fullmatch(version):
            raise RegistryError(f"API {api_id}: invalid contract_version")
        if not isinstance(api.get("enabled"), bool):
            raise RegistryError(f"API {api_id}: enabled must be boolean")
        if not api["enabled"]:
            continue

        routes_path = safe_repo_path(api.get("routes_file"), repo_root, f"API {api_id} routes_file")
        if not routes_path.is_file():
            raise RegistryError(f"API {api_id}: route manifest not found: {api.get('routes_file')}")
        adapter_root = safe_repo_path(api.get("adapter_root", ""), repo_root, f"API {api_id} adapter_root")
        route_doc = load_yaml(routes_path)
        routes = route_doc.get("routes")
        if not isinstance(routes, list):
            raise RegistryError(f"API {api_id}: route manifest must contain a routes list")
        prefix = api.get("route_prefix", "")
        if prefix:
            safe_route(prefix, f"API {api_id} route_prefix")
        elif not isinstance(prefix, str):
            raise RegistryError(f"API {api_id}: route_prefix must be a string")

        for route in routes:
            if not isinstance(route, dict):
                raise RegistryError(f"API {api_id}: route must be a mapping")
            path, method, script = route.get("path"), route.get("method", "GET"), route.get("script")
            safe_route(path, f"API {api_id} route path", allow_root=True)
            auth = route.get("auth", False)
            if not isinstance(auth, bool):
                raise RegistryError(f"API {api_id}: route auth must be boolean")
            if not isinstance(method, str) or method.upper() not in METHODS:
                raise RegistryError(f"API {api_id}: unsupported method {method!r}")
            method = method.upper()
            script_path = safe_repo_path(script, adapter_root, f"API {api_id} route script")
            if not script_path.is_file():
                raise RegistryError(f"API {api_id}: adapter script not found: {script}")
            composed_path = f"{prefix}{path}" if prefix and path != "/" else (prefix or path)
            safe_route(composed_path, f"API {api_id} composed route", allow_root=True)
            key = (composed_path, method)
            if key in route_owners:
                raise RegistryError(
                    f"route collision {method} {composed_path}: "
                    f"{route_owners[key]} and {api_id}"
                )
            route_owners[key] = api_id
            item = dict(route)
            item["path"] = composed_path
            item["method"] = method
            item["script"] = script_path.relative_to(repo_root.resolve()).as_posix()
            item["api_id"] = api_id
            item["api_owner"] = api["owner"]
            item["api_contract_version"] = api["contract_version"]
            merged.append(item)

    return {"schema_version": "1.0", "collision_policy": "reject", "routes": merged}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--registry", required=True, type=Path)
    parser.add_argument("--repo-root", default=Path.cwd(), type=Path)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    try:
        result = compose(args.registry.resolve(), args.repo_root.resolve())
        if args.output and not args.dry_run:
            args.output.parent.mkdir(parents=True, exist_ok=True)
            with args.output.open("w", encoding="utf-8") as stream:
                yaml.safe_dump(result, stream, sort_keys=False, allow_unicode=True)
        print(f"valid: composed {len(result['routes'])} routes")
        for route in result["routes"]:
            print(f"{route['method']} {route['path']} [{route['api_id']}]")
        if args.output and not args.dry_run:
            print(f"wrote: {args.output}")
        return 0
    except RegistryError as exc:
        print(f"invalid API registry: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
